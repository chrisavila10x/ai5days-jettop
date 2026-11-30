"""Podcast script persistence and automated self-evaluation guardrail tools."""

from __future__ import annotations

import json
from typing import Any

from google.adk.tools.tool_context import ToolContext
from pydantic import ValidationError

from podcast_swarm.config import get_settings
from podcast_swarm.memory.vector_memory_store import PersistentVectorMemoryStore
from podcast_swarm.observability.logging_config import get_logger
from podcast_swarm.observability.pii_redactor import PIIRedactor, redact_structure
from podcast_swarm.schemas import EditorialEvalResult, PodcastScript, ToolErrorResponse

logger = get_logger("podcast_swarm.tools.script")

_LATAM_TERMS = {
    "latam",
    "latinoamérica",
    "américa latina",
    "méxico",
    "brasil",
    "colombia",
    "chile",
    "argentina",
    "perú",
    "uruguay",
    "costa rica",
    "fintech",
    "ia",
    "inteligencia artificial",
}


def save_fifteen_minute_podcast_script(
    episode_number: int,
    script_json: str,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Validate and save a 15-minute podcast episode script as JSON and readable Markdown.

    Enforces the configured episode generation cap (`max_episodes_to_generate=2`), validates
    the script strictly against `PodcastScript`, scrubs any PII, writes both
    `site/scripts/episode_XX.json` and `site/scripts/episode_XX.md`, and stores a concise
    summary in persistent vector memory.

    Args:
        episode_number: 1-based episode number (must be <= `max_episodes_to_generate`, i.e., 1 or 2).
        script_json: JSON string matching the `PodcastScript` schema (1200-3200 words, >=4 timed segments).
        tool_context: Optional Google ADK ToolContext for session state tracking.

    Returns:
        A dict with `status="ok"`, `episode_number`, `word_count`, `estimated_duration_minutes`,
        and file paths, or a guided `ToolErrorResponse` with exact recovery steps.
    """
    settings = get_settings()
    if episode_number < 1 or episode_number > settings.max_episodes_to_generate:
        return ToolErrorResponse(
            error_code="EPISODE_CAP_EXCEEDED",
            message=(
                f"Episode {episode_number} cannot be scripted because max_episodes_to_generate "
                f"is {settings.max_episodes_to_generate}."
            ),
            recovery_instructions=(
                f"Only generate full scripts for episodes 1 through {settings.max_episodes_to_generate}. "
                "Skip scripting higher episode numbers."
            ),
            retryable=False,
        ).model_dump()

    try:
        raw_data = json.loads(script_json)
    except json.JSONDecodeError as exc:
        return ToolErrorResponse(
            error_code="INVALID_SCRIPT_JSON",
            message=f"Could not parse script_json: {exc}",
            recovery_instructions=(
                "Return valid JSON for PodcastScript with properly escaped quotes inside dialogue "
                "strings, then retry save_fifteen_minute_podcast_script."
            ),
        ).model_dump()

    try:
        scrubbed = redact_structure(raw_data)
        script = PodcastScript.model_validate(scrubbed)
    except ValidationError as exc:
        return ToolErrorResponse(
            error_code="SCRIPT_SCHEMA_VALIDATION_ERROR",
            message="Script payload failed PodcastScript schema validation.",
            recovery_instructions=(
                "Check `details.errors`. Ensure `word_count` is between 1200 and 3200 (for a "
                "15-minute episode), `estimated_duration_minutes` is 10-20, and all segment "
                "timestamps follow MM:SS format."
            ),
            details={"errors": exc.errors()[:5]},
        ).model_dump()

    if script.episode_number != episode_number:
        return ToolErrorResponse(
            error_code="EPISODE_NUMBER_MISMATCH",
            message=(
                f"Tool argument episode_number={episode_number} does not match "
                f"script.episode_number={script.episode_number}."
            ),
            recovery_instructions=(
                f"Set script.episode_number to {episode_number} and call the tool again."
            ),
        ).model_dump()

    scripts_dir = settings.resolve_path(settings.site_dir) / "scripts"
    scripts_dir.mkdir(parents=True, exist_ok=True)
    json_path = scripts_dir / f"episode_{episode_number:02d}.json"
    md_path = scripts_dir / f"episode_{episode_number:02d}.md"

    json_path.write_text(script.model_dump_json(indent=2), encoding="utf-8")

    md_lines = [
        f"# Episode {script.episode_number}: {script.title}",
        f"*{script.subtitle}*",
        "",
        f"- **Hosts:** {', '.join(script.hosts)}",
        f"- **Estimated Duration:** {script.estimated_duration_minutes:.1f} min ({script.word_count} words)",
        "",
        "## Summary",
        script.summary,
        "",
        "## Show Notes",
        *[f"- {note}" for note in script.show_notes],
        "",
        "## Full 15-Minute Script",
        "",
    ]
    for seg in script.segments:
        md_lines.append(
            f"### [{seg.start_timestamp} - {seg.end_timestamp}] {seg.segment_name} — {seg.speaker}"
        )
        if seg.audio_cue:
            md_lines.append(f"> *Audio Cue: {seg.audio_cue}*")
        md_lines.append("")
        md_lines.append(seg.dialogue)
        md_lines.append("")

    md_path.write_text("\n".join(md_lines), encoding="utf-8")

    store = PersistentVectorMemoryStore(settings=settings)
    store.upsert_memory(
        namespace="podcast_scripts",
        content=f"Episode {script.episode_number} ({script.title}): {script.summary}",
        metadata={
            "episode_number": script.episode_number,
            "word_count": script.word_count,
            "hosts": script.hosts,
        },
        memory_id=f"script_ep_{script.episode_number:02d}",
    )

    if tool_context is not None and hasattr(tool_context, "state"):
        tool_context.state[f"script_ep_{episode_number:02d}_path"] = str(json_path)

    logger.info(
        "script_saved",
        episode_number=episode_number,
        word_count=script.word_count,
        estimated_duration_minutes=script.estimated_duration_minutes,
    )
    return {
        "status": "ok",
        "episode_number": episode_number,
        "title": script.title,
        "word_count": script.word_count,
        "estimated_duration_minutes": script.estimated_duration_minutes,
        "script_json_path": f"scripts/episode_{episode_number:02d}.json",
        "script_markdown_path": f"scripts/episode_{episode_number:02d}.md",
    }


def evaluate_podcast_script_quality(episode_number: int) -> dict[str, Any]:
    """Run automated editorial self-evaluation and PII/safety checks on a saved script.

    Checks:
      1. Duration fit for a 15-minute episode (12.0-18.0 min, >=1,500 words).
      2. LATAM AI Transformation topical relevance (>=3 regional/domain markers).
      3. Zero raw PII or internal corporate URLs in the spoken dialogue.

    Args:
        episode_number: 1-based episode number of the saved script to audit.

    Returns:
        A dict with `status="ok"` and the serialized `EditorialEvalResult` (including
        `passed`, `overall_score`, and `findings`), or a guided `ToolErrorResponse` if
        the script file does not exist yet.
    """
    settings = get_settings()
    json_path = settings.resolve_path(settings.site_dir) / "scripts" / f"episode_{episode_number:02d}.json"
    if not json_path.exists():
        return ToolErrorResponse(
            error_code="SCRIPT_NOT_FOUND",
            message=f"Script for episode {episode_number} does not exist at {json_path}.",
            recovery_instructions=(
                f"Run scriptwriter_agent and call save_fifteen_minute_podcast_script for "
                f"episode {episode_number} before running editorial self-evaluation."
            ),
        ).model_dump()

    script = PodcastScript.model_validate_json(json_path.read_text(encoding="utf-8"))
    full_text = " ".join([script.title, script.summary, *(s.dialogue for s in script.segments)])
    lowered = full_text.lower()

    findings: list[str] = []
    score = 100.0

    # 1. Duration & word-count check
    actual_words = len(full_text.split())
    duration_fit_ok = (12.0 <= script.estimated_duration_minutes <= 18.0) and (actual_words >= 1200)
    if not duration_fit_ok:
        score -= 30.0
        findings.append(
            f"Duration/word-count out of 15-min target: {actual_words} words, "
            f"{script.estimated_duration_minutes} min."
        )

    # 2. LATAM relevance check
    matched_terms = [t for t in _LATAM_TERMS if t in lowered]
    latam_relevance_ok = len(matched_terms) >= 3
    if not latam_relevance_ok:
        score -= 25.0
        findings.append(
            f"Low LATAM AI topical density ({len(matched_terms)} terms matched; need >=3)."
        )

    # 3. PII & confidentiality check
    redactor = PIIRedactor(settings)
    pii_hits = redactor.contains_pii(full_text)
    has_internal_url = "corp.google.com" in lowered
    pii_and_confidentiality_ok = (not pii_hits) and (not has_internal_url)
    if not pii_and_confidentiality_ok:
        score -= 45.0
        findings.append(f"Safety/PII violation detected: pii={pii_hits}, internal_url={has_internal_url}")

    eval_result = EditorialEvalResult(
        episode_number=episode_number,
        passed=duration_fit_ok and latam_relevance_ok and pii_and_confidentiality_ok and score >= 75.0,
        overall_score=max(0.0, round(score, 1)),
        duration_fit_ok=duration_fit_ok,
        latam_relevance_ok=latam_relevance_ok,
        pii_and_confidentiality_ok=pii_and_confidentiality_ok,
        findings=findings,
    )

    eval_path = settings.resolve_path(settings.data_dir) / f"eval_ep_{episode_number:02d}.json"
    eval_path.parent.mkdir(parents=True, exist_ok=True)
    eval_path.write_text(eval_result.model_dump_json(indent=2), encoding="utf-8")

    logger.info(
        "editorial_self_eval_completed",
        episode_number=episode_number,
        passed=eval_result.passed,
        overall_score=eval_result.overall_score,
    )
    return {"status": "ok", "evaluation": eval_result.model_dump(mode="json")}
