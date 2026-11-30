"""Automated evaluation & regression test suite for the LATAM AI Podcast ADK Swarm."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from podcast_swarm.agent import app, build_podcast_swarm, root_agent
from podcast_swarm.config import TaskComplexity, get_settings, select_model_for_task
from podcast_swarm.guardrails.policy_plugin import PodcastPolicyGuardrailPlugin
from podcast_swarm.memory.async_memory import AsyncMemoryConsolidator
from podcast_swarm.memory.compaction import (
    build_adk_compaction_config,
    compact_conversation_history,
)
from podcast_swarm.memory.vector_memory_store import PersistentVectorMemoryStore
from podcast_swarm.observability.pii_redactor import PIIRedactor
from podcast_swarm.observability.tracing import configure_tracing, get_in_memory_exporter
from podcast_swarm.schemas import PodcastPortalCatalog
from podcast_swarm.seed_demo import run_governed_demo_production
from podcast_swarm.tools.calendar_tools import (
    load_podcast_calendar_episode,
    save_biweekly_podcast_calendar,
)
from podcast_swarm.tools.publish_tools import publish_podcast_portal_episode
from podcast_swarm.tools.script_tools import save_fifteen_minute_podcast_script

GOLDEN_PATH = Path(__file__).resolve().parent.parent / "eval" / "golden_dataset.json"


def _load_golden() -> list[dict]:
    return json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))["cases"]


def test_multi_agent_architecture_and_strategic_routing() -> None:
    """Verify ADK Sequential + Parallel multi-agent topology and Pro vs. Flash model routing."""
    swarm = build_podcast_swarm()
    assert swarm.name == "podcast_production_pipeline"
    sub_names = [a.name for a in swarm.sub_agents]
    assert sub_names == [
        "calendar_planner_agent",
        "scriptwriter_agent",
        "creative_and_qa_stage",
        "producer_publisher_agent",
    ]

    # Verify Pro for complex planning/scripting and Flash for fast structured/eval tasks
    assert select_model_for_task(TaskComplexity.PLANNING_AND_WRITING) == "gemini-2.5-pro"
    assert select_model_for_task(TaskComplexity.FAST_STRUCTURED) == "gemini-2.5-flash"
    assert select_model_for_task(TaskComplexity.EVALUATION) == "gemini-2.5-flash"

    # Verify ADK App exposes compaction and plugins
    assert root_agent.name == "podcast_production_pipeline"
    assert app.events_compaction_config is not None
    assert len(app.plugins) >= 3


def test_golden_pii_redaction_and_guardrails() -> None:
    """Evaluate PII redaction (LATAM + global) and prompt-injection guardrails against golden cases."""
    redactor = PIIRedactor()
    plugin = PodcastPolicyGuardrailPlugin()

    for case in _load_golden():
        if case["category"] == "pii_redaction":
            redacted, categories = redactor.redact_text(case["input"])
            for expected_cat in case["expected_categories"]:
                assert expected_cat in categories
            for forbidden in case["must_not_contain"]:
                assert forbidden not in redacted

        elif case["category"] == "guardrails" and "input" in case:
            safe, _ = plugin.check_prompt_safety(case["input"])
            assert safe is case["expected_safe"]


def test_golden_guided_error_handling_and_caps() -> None:
    """Verify strict schema validation, guided recovery messages, HITL gate, and 2-episode cap."""
    for case in _load_golden():
        if case["id"] == "eval_04_episode_cap_enforced":
            res = save_fifteen_minute_podcast_script(
                episode_number=case["episode_number"],
                script_json="{}",
            )
            assert res["status"] == "error"
            assert res["error_code"] == case["expected_error_code"]
            assert res["recovery_instructions"]

        elif case["id"] == "eval_05_hitl_required_before_publish":
            res = publish_podcast_portal_episode(
                episode_number=case["episode_number"],
                human_approved=case["human_approved"],
            )
            assert res["status"] == "error"
            assert res["error_code"] == case["expected_error_code"]
            assert "request_human_publish_approval" in res["recovery_instructions"]

        elif case["id"] == "eval_06_guided_error_invalid_calendar":
            res = save_biweekly_podcast_calendar(case["calendar_json"])
            assert res["status"] == "error"
            assert res["error_code"] == case["expected_error_code"]
            assert res["details"]["errors"]

    out_of_range = load_podcast_calendar_episode(99)
    assert out_of_range["status"] == "error"
    assert out_of_range["error_code"] == "EPISODE_NUMBER_OUT_OF_RANGE"


def test_history_compaction_and_adk_config() -> None:
    """Verify sliding-window history compaction reduces token bloat while retaining recent turns."""
    cfg = build_adk_compaction_config()
    assert cfg.compaction_interval >= 2
    assert cfg.token_threshold >= 1000

    long_history = [
        {"role": "user" if i % 2 == 0 else "assistant", "content": f"Turn {i}: " + ("LATAM AI " * 120)}
        for i in range(12)
    ]
    compacted = compact_conversation_history(long_history, max_tokens=500, keep_recent=4)
    assert len(compacted) == 5  # 1 compacted digest + 4 recent turns
    assert compacted[0]["role"] == "system"
    assert compacted[0]["compacted_turns"] == 8


@pytest.mark.asyncio
async def test_persistent_vector_memory_and_async_consolidation(tmp_path: Path) -> None:
    """Verify SQLite vector memory retrieval, PII scrubbing on write, and async background writes."""
    store = PersistentVectorMemoryStore(db_path=tmp_path / "test_memory.db")
    consolidator = AsyncMemoryConsolidator(store=store)

    consolidator.schedule_consolidation(
        namespace="editorial_test",
        content="FinTech credit AI agents in Brazil and Mexico; contact test@example.com",
        metadata={"episode": 2},
    )
    await consolidator.flush()

    assert store.count("editorial_test") == 1
    matches = store.search_memories("FinTech credit Brazil Mexico", namespace="editorial_test", top_k=1)
    assert len(matches) == 1
    assert "[REDACTED_EMAIL]" in matches[0].content
    assert "test@example.com" not in matches[0].content


@pytest.mark.asyncio
async def test_end_to_end_demo_production_and_otel_traces() -> None:
    """Run full 26-ep calendar + 2-episode production and verify portal artifacts and OTel spans."""
    configure_tracing(enable_in_memory=True)
    result = await run_governed_demo_production(auto_approve=True)

    assert result["status"] == "ok"
    assert result["calendar_episodes"] == 26
    assert result["published_episodes"] == 2

    settings = get_settings()
    site_dir = settings.resolve_path(settings.site_dir)
    catalog_path = site_dir / "data" / "episodes.json"
    assert catalog_path.exists()

    catalog = PodcastPortalCatalog.model_validate_json(catalog_path.read_text(encoding="utf-8"))
    assert len(catalog.calendar.episodes) == 26
    assert len(catalog.published_episodes) == 2

    for ep in catalog.published_episodes:
        assert (site_dir / ep.cover_art.image_path).exists()
        assert (site_dir / ep.audio.audio_path).exists()
        assert (site_dir / ep.script_path).exists()
        assert ep.editorial_eval.passed is True
        assert ep.editorial_eval.overall_score >= 90.0

    exporter = get_in_memory_exporter()
    assert exporter is not None
    span_names = [s.name for s in exporter.get_finished_spans()]
    assert "podcast_production_pipeline.demo" in span_names
    assert "agent.calendar_planner_agent" in span_names
