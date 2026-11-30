"""Calendar management and semantic memory lookup tools with strict schema validation."""

from __future__ import annotations

import json
from typing import Any

from google.adk.tools.tool_context import ToolContext
from pydantic import ValidationError

from podcast_swarm.config import get_settings
from podcast_swarm.memory.vector_memory_store import PersistentVectorMemoryStore
from podcast_swarm.observability.logging_config import get_logger
from podcast_swarm.observability.pii_redactor import redact_structure
from podcast_swarm.schemas import AnnualPodcastCalendar, ToolErrorResponse

logger = get_logger("podcast_swarm.tools.calendar")


def save_biweekly_podcast_calendar(
    calendar_json: str,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Validate and persist the 1-year biweekly (26-episode) podcast editorial calendar.

    Validates the input JSON strictly against the `AnnualPodcastCalendar` Pydantic schema,
    scrubs any accidental PII, writes the canonical calendar to `data/calendar.json` and
    `site/data/calendar.json`, and indexes the editorial mission in persistent vector memory.

    Args:
        calendar_json: JSON string conforming to the `AnnualPodcastCalendar` schema with
            exactly 26 biweekly episodes numbered 1 through 26.
        tool_context: Optional Google ADK ToolContext for storing session state summaries.

    Returns:
        A dict with `status="ok"`, `episode_count=26`, `calendar_path`, and a list of the
        first two episodes queued for full production. On validation failure, returns a
        guided `ToolErrorResponse` with recovery instructions.
    """
    settings = get_settings()
    try:
        raw_data = json.loads(calendar_json)
    except json.JSONDecodeError as exc:
        return ToolErrorResponse(
            error_code="INVALID_JSON",
            message=f"Could not parse calendar_json: {exc}",
            recovery_instructions=(
                "Ensure calendar_json is valid RFC-8259 JSON with double-quoted keys and "
                "no trailing commas, then call save_biweekly_podcast_calendar again."
            ),
        ).model_dump()

    try:
        scrubbed = redact_structure(raw_data)
        calendar = AnnualPodcastCalendar.model_validate(scrubbed)
    except ValidationError as exc:
        return ToolErrorResponse(
            error_code="CALENDAR_SCHEMA_VALIDATION_ERROR",
            message="Calendar payload failed AnnualPodcastCalendar schema validation.",
            recovery_instructions=(
                "Fix the validation errors listed in `details.errors`. Make sure `cadence` "
                "is 'biweekly' and `episodes` has exactly 26 entries numbered 1..26."
            ),
            details={"errors": exc.errors()[:5]},
        ).model_dump()

    data_path = settings.resolve_path(settings.data_dir) / "calendar.json"
    site_path = settings.resolve_path(settings.site_dir) / "data" / "calendar.json"
    data_path.parent.mkdir(parents=True, exist_ok=True)
    site_path.parent.mkdir(parents=True, exist_ok=True)

    serialized = calendar.model_dump_json(indent=2)
    data_path.write_text(serialized, encoding="utf-8")
    site_path.write_text(serialized, encoding="utf-8")

    # Persist editorial arc to semantic vector memory for cross-session continuity.
    store = PersistentVectorMemoryStore(settings=settings)
    store.upsert_memory(
        namespace="editorial_calendar",
        content=f"{calendar.podcast_name} ({calendar.year}): {calendar.editorial_mission}",
        metadata={"year": calendar.year, "episode_count": len(calendar.episodes)},
        memory_id=f"calendar_{calendar.year}",
    )

    if tool_context is not None and hasattr(tool_context, "state"):
        tool_context.state["calendar_year"] = calendar.year
        tool_context.state["calendar_episode_count"] = len(calendar.episodes)
        tool_context.state["calendar_path"] = str(data_path)

    logger.info(
        "calendar_saved",
        year=calendar.year,
        episode_count=len(calendar.episodes),
        path=str(data_path),
    )
    return {
        "status": "ok",
        "podcast_name": calendar.podcast_name,
        "year": calendar.year,
        "episode_count": len(calendar.episodes),
        "calendar_path": str(data_path),
        "production_queue": [
            {"episode_number": ep.episode_number, "title": ep.title, "theme": ep.theme}
            for ep in calendar.episodes[: settings.max_episodes_to_generate]
        ],
    }


def load_podcast_calendar_episode(episode_number: int) -> dict[str, Any]:
    """Load a single episode's editorial brief from the saved 1-year biweekly calendar.

    Args:
        episode_number: 1-based episode number between 1 and 26.

    Returns:
        A dict with `status="ok"` and the full `episode` object from `AnnualPodcastCalendar`,
        or a guided `ToolErrorResponse` if the calendar has not been generated yet or the
        requested episode number is out of bounds.
    """
    if not isinstance(episode_number, int) or episode_number < 1 or episode_number > 26:
        return ToolErrorResponse(
            error_code="EPISODE_NUMBER_OUT_OF_RANGE",
            message=f"Episode number {episode_number} is invalid; expected integer 1..26.",
            recovery_instructions=(
                "Call load_podcast_calendar_episode with an integer `episode_number` "
                "between 1 and 26 (and between 1 and 2 for full script production)."
            ),
        ).model_dump()

    settings = get_settings()
    data_path = settings.resolve_path(settings.data_dir) / "calendar.json"
    if not data_path.exists():
        return ToolErrorResponse(
            error_code="CALENDAR_NOT_FOUND",
            message="No saved biweekly podcast calendar exists yet.",
            recovery_instructions=(
                "Run calendar_planner_agent and call save_biweekly_podcast_calendar first "
                "before attempting to load individual episode briefs."
            ),
            retryable=True,
        ).model_dump()

    calendar = AnnualPodcastCalendar.model_validate_json(data_path.read_text(encoding="utf-8"))
    for ep in calendar.episodes:
        if ep.episode_number == episode_number:
            return {
                "status": "ok",
                "podcast_name": calendar.podcast_name,
                "episode": ep.model_dump(mode="json"),
            }

    return ToolErrorResponse(
        error_code="EPISODE_NOT_FOUND",
        message=f"Episode {episode_number} was not found in the saved calendar.",
        recovery_instructions="Regenerate the calendar with 26 sequential episodes (1..26).",
    ).model_dump()


def search_editorial_memory(query: str, top_k: int = 3) -> dict[str, Any]:
    """Search the persistent vector memory store for past themes, terminology, and continuity.

    Args:
        query: Natural-language search query describing the topic, region, or episode theme.
        top_k: Maximum number of relevant memory records to return (1 to 10).

    Returns:
        A dict with `status="ok"` and `matches` ranked by cosine similarity score.
    """
    bounded_k = max(1, min(int(top_k), 10))
    store = PersistentVectorMemoryStore()
    results = store.search_memories(query=query, top_k=bounded_k)
    return {
        "status": "ok",
        "query": query,
        "match_count": len(results),
        "matches": [
            {
                "memory_id": rec.memory_id,
                "namespace": rec.namespace,
                "score": rec.score,
                "content": rec.content,
                "metadata": rec.metadata,
            }
            for rec in results
        ],
    }
