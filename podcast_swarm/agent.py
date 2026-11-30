"""Google ADK Multi-Agent Podcast Production Swarm ('AI Transformation in LATAM').

Architecture (Coordinator / Sequential + Parallel Pattern):
    podcast_production_pipeline (SequentialAgent)
      ├── 1. calendar_planner_agent       (LlmAgent, Gemini Pro)   -> 26-ep biweekly calendar
      ├── 2. scriptwriter_agent           (LlmAgent, Gemini Pro)   -> 15-min scripts (Ep 1 & 2)
      ├── 3. creative_and_qa_stage        (ParallelAgent)
      │     ├── cover_art_agent           (LlmAgent, Gemini Flash) -> Cover art + graphic desc
      │     └── editorial_self_eval_agent (LlmAgent, Gemini Flash) -> Quality & PII self-eval
      └── 4. producer_publisher_agent     (LlmAgent, Gemini Flash) -> Audio + HITL + Web Portal

Exposes `root_agent` and `app` for `adk web`, `adk run`, and `adk api_server`.
"""

from __future__ import annotations

from google.adk.agents import LlmAgent, ParallelAgent, SequentialAgent
from google.adk.apps.app import App
from google.adk.runners import Runner
from google.adk.sessions import DatabaseSessionService

from podcast_swarm.config import SwarmSettings, TaskComplexity, get_settings, select_model_for_task
from podcast_swarm.guardrails.policy_plugin import PodcastPolicyGuardrailPlugin
from podcast_swarm.memory.async_memory import AsyncMemoryConsolidator, AsyncMemoryPlugin
from podcast_swarm.memory.compaction import build_adk_compaction_config
from podcast_swarm.observability.intent_outcome import IntentOutcomeObservabilityPlugin
from podcast_swarm.observability.logging_config import configure_logging
from podcast_swarm.observability.tracing import configure_tracing
from podcast_swarm.prompts import (
    CALENDAR_PLANNER_INSTRUCTION,
    COVER_ART_INSTRUCTION,
    EDITORIAL_SELF_EVAL_INSTRUCTION,
    PRODUCER_PUBLISHER_INSTRUCTION,
    SCRIPTWRITER_INSTRUCTION,
)
from podcast_swarm.tools.calendar_tools import (
    load_podcast_calendar_episode,
    save_biweekly_podcast_calendar,
    search_editorial_memory,
)
from podcast_swarm.tools.media_tools import (
    generate_episode_cover_artwork,
    synthesize_podcast_episode_audio,
)
from podcast_swarm.tools.publish_tools import (
    publish_podcast_portal_episode,
    request_human_publish_approval,
)
from podcast_swarm.tools.script_tools import (
    evaluate_podcast_script_quality,
    save_fifteen_minute_podcast_script,
)


def build_podcast_swarm(settings: SwarmSettings | None = None) -> SequentialAgent:
    """Construct the multi-agent ADK pipeline with strategic model routing."""
    cfg = settings or get_settings()

    pro_model = select_model_for_task(TaskComplexity.PLANNING_AND_WRITING, cfg)
    flash_model = select_model_for_task(TaskComplexity.FAST_STRUCTURED, cfg)
    eval_model = select_model_for_task(TaskComplexity.EVALUATION, cfg)

    calendar_planner_agent = LlmAgent(
        name="calendar_planner_agent",
        model=pro_model,
        description="Designs the 1-year biweekly (26-episode) editorial calendar for AI Transformation in LATAM.",
        instruction=CALENDAR_PLANNER_INSTRUCTION,
        tools=[search_editorial_memory, save_biweekly_podcast_calendar],
        output_key="calendar_summary",
    )

    scriptwriter_agent = LlmAgent(
        name="scriptwriter_agent",
        model=pro_model,
        description="Writes broadcast-ready 15-minute podcast scripts for Episodes 1 and 2 from the calendar.",
        instruction=SCRIPTWRITER_INSTRUCTION,
        tools=[
            load_podcast_calendar_episode,
            search_editorial_memory,
            save_fifteen_minute_podcast_script,
        ],
        output_key="scripts_summary",
    )

    cover_art_agent = LlmAgent(
        name="cover_art_agent",
        model=flash_model,
        description="Creates thematic cover artwork and Spanish graphic descriptions for Episodes 1 and 2.",
        instruction=COVER_ART_INSTRUCTION,
        tools=[load_podcast_calendar_episode, generate_episode_cover_artwork],
        output_key="cover_art_summary",
    )

    editorial_self_eval_agent = LlmAgent(
        name="editorial_self_eval_agent",
        model=eval_model,
        description="Audits generated scripts for 15-minute pacing, LATAM relevance, and zero PII.",
        instruction=EDITORIAL_SELF_EVAL_INSTRUCTION,
        tools=[evaluate_podcast_script_quality],
        output_key="editorial_eval_summary",
    )

    creative_and_qa_stage = ParallelAgent(
        name="creative_and_qa_stage",
        description="Runs Cover Art generation and Editorial Self-Evaluation concurrently.",
        sub_agents=[cover_art_agent, editorial_self_eval_agent],
    )

    producer_publisher_agent = LlmAgent(
        name="producer_publisher_agent",
        model=flash_model,
        description=(
            "Consolidates assets, synthesizes podcast audio, enforces Human-in-the-Loop approval, "
            "and publishes Episodes 1 and 2 to the Podcast Web Portal."
        ),
        instruction=PRODUCER_PUBLISHER_INSTRUCTION,
        tools=[
            synthesize_podcast_episode_audio,
            request_human_publish_approval,
            publish_podcast_portal_episode,
        ],
        output_key="publication_summary",
    )

    return SequentialAgent(
        name="podcast_production_pipeline",
        description=(
            "End-to-end Google ADK multi-agent studio producing a 1-year biweekly LATAM AI "
            "Transformation podcast calendar and 2 full episodes (scripts, cover art, audio, portal)."
        ),
        sub_agents=[
            calendar_planner_agent,
            scriptwriter_agent,
            creative_and_qa_stage,
            producer_publisher_agent,
        ],
    )


def build_adk_app(settings: SwarmSettings | None = None) -> App:
    """Wrap the root swarm in an ADK App with compaction, guardrails, observability, and async memory."""
    cfg = settings or get_settings()
    configure_logging(cfg)
    configure_tracing(cfg)

    swarm = build_podcast_swarm(cfg)
    return App(
        name="latam_ai_podcast_swarm",
        root_agent=swarm,
        events_compaction_config=build_adk_compaction_config(cfg),
        plugins=[
            PodcastPolicyGuardrailPlugin(cfg),
            IntentOutcomeObservabilityPlugin(),
            AsyncMemoryPlugin(AsyncMemoryConsolidator()),
        ],
    )


def build_persistent_runner(settings: SwarmSettings | None = None) -> Runner:
    """Create an ADK Runner backed by persistent SQLite/Cloud SQL DatabaseSessionService."""
    cfg = settings or get_settings()
    cfg.resolve_path(cfg.data_dir).mkdir(parents=True, exist_ok=True)
    session_service = DatabaseSessionService(db_url=cfg.session_db_url)
    adk_app = build_adk_app(cfg)
    return Runner(app=adk_app, session_service=session_service)


# Module-level exports discovered automatically by `adk web` / `adk run`.
root_agent = build_podcast_swarm()
app = build_adk_app()
