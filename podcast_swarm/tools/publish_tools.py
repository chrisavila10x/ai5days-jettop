"""Human-in-the-Loop (HITL) approval hook and static web portal publisher tools."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from google.adk.tools.tool_context import ToolContext

from podcast_swarm.config import get_settings
from podcast_swarm.observability.logging_config import get_logger
from podcast_swarm.schemas import (
    AnnualPodcastCalendar,
    AudioAsset,
    CoverArtAsset,
    EditorialEvalResult,
    PodcastPortalCatalog,
    PodcastScript,
    PublishedEpisode,
    ToolErrorResponse,
)

logger = get_logger("podcast_swarm.tools.publish")


def request_human_publish_approval(
    episode_number: int,
    summary_for_reviewer: str,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Explicit Human-in-the-Loop (HITL) confirmation gate before publishing a public episode.

    Uses Google ADK's native `ToolContext.request_confirmation(...)` pause mechanism when
    invoked inside an ADK runner, requiring a human reviewer to confirm publication before
    `publish_podcast_portal_episode` can write to the public web portal.

    Args:
        episode_number: 1-based episode index awaiting publication approval.
        summary_for_reviewer: Concise summary of the episode title, self-eval score, and assets.
        tool_context: Optional Google ADK ToolContext supporting `request_confirmation`.

    Returns:
        A dict indicating `approval_status` (`"approved"` or `"pending_human_confirmation"`).
    """
    settings = get_settings()

    if tool_context is not None:
        confirmation = getattr(tool_context, "tool_confirmation", None)
        if confirmation is not None:
            if confirmation.confirmed:
                logger.info("hitl_publish_approved", episode_number=episode_number, mode="adk_confirmation")
                return {
                    "status": "ok",
                    "approval_status": "approved",
                    "episode_number": episode_number,
                    "reviewer_note": "Confirmed by human reviewer via ADK HITL hook.",
                }
            return ToolErrorResponse(
                error_code="HUMAN_REJECTED_PUBLISH",
                message=f"Human reviewer rejected publication of episode {episode_number}.",
                recovery_instructions=(
                    "Do NOT publish this episode. Ask the user which revisions are needed "
                    "for the script, cover art, or audio."
                ),
                retryable=False,
            ).model_dump()

        if not settings.auto_approve_publish and hasattr(tool_context, "request_confirmation"):
            tool_context.request_confirmation(
                hint=(
                    f"Approve publishing Episode {episode_number} to the public Podcast Web Portal? "
                    f"Summary: {summary_for_reviewer}"
                ),
                payload={
                    "episode_number": episode_number,
                    "summary": summary_for_reviewer,
                    "action": "publish_podcast_portal_episode",
                },
            )
            logger.info("hitl_publish_paused_for_human", episode_number=episode_number)
            return {
                "status": "pending",
                "approval_status": "pending_human_confirmation",
                "episode_number": episode_number,
                "message": "Execution paused awaiting explicit human confirmation.",
            }

    if settings.auto_approve_publish:
        logger.info("hitl_publish_approved", episode_number=episode_number, mode="auto_approve_flag")
        return {
            "status": "ok",
            "approval_status": "approved",
            "episode_number": episode_number,
            "reviewer_note": "Approved via explicit AUTO_APPROVE_PUBLISH=true policy flag.",
        }

    return {
        "status": "pending",
        "approval_status": "pending_human_confirmation",
        "episode_number": episode_number,
        "message": (
            "Human confirmation required. Re-run with explicit confirmation or "
            "AUTO_APPROVE_PUBLISH=true for non-interactive evaluation."
        ),
    }


def publish_podcast_portal_episode(
    episode_number: int,
    human_approved: bool = False,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Consolidate calendar, script, cover art, audio, and self-eval into the web portal.

    Refuses to publish unless `human_approved=True` (enforcing the HITL guardrail). Updates
    `site/data/episodes.json` and ensures `site/index.html` renders all published episodes,
    playable audio players, graphic descriptions, full scripts, and the 26-episode calendar.

    Args:
        episode_number: 1-based episode index to publish (1 or 2).
        human_approved: Must be True after `request_human_publish_approval` returns approved.
        tool_context: Optional Google ADK ToolContext.

    Returns:
        A dict with `status="ok"`, `portal_url_path`, and `published_episode_count`, or a
        guided `ToolErrorResponse` if approval or required upstream artifacts are missing.
    """
    settings = get_settings()
    if not human_approved:
        return ToolErrorResponse(
            error_code="HUMAN_APPROVAL_REQUIRED",
            message="Publishing to the public web portal requires explicit human approval.",
            recovery_instructions=(
                f"Call request_human_publish_approval(episode_number={episode_number}, ...) first, "
                "obtain approval, and then call publish_podcast_portal_episode with human_approved=True."
            ),
            retryable=True,
        ).model_dump()

    data_dir = settings.resolve_path(settings.data_dir)
    site_dir = settings.resolve_path(settings.site_dir)

    cal_path = data_dir / "calendar.json"
    script_path = site_dir / "scripts" / f"episode_{episode_number:02d}.json"
    cover_path = data_dir / f"cover_ep_{episode_number:02d}.json"
    audio_path = data_dir / f"audio_ep_{episode_number:02d}.json"
    eval_path = data_dir / f"eval_ep_{episode_number:02d}.json"

    missing = [
        name
        for name, p in [
            ("calendar", cal_path),
            ("script", script_path),
            ("cover_art", cover_path),
            ("audio", audio_path),
            ("editorial_eval", eval_path),
        ]
        if not p.exists()
    ]
    if missing:
        return ToolErrorResponse(
            error_code="MISSING_UPSTREAM_ARTIFACTS",
            message=f"Cannot publish episode {episode_number}; missing: {', '.join(missing)}.",
            recovery_instructions=(
                f"Generate the missing upstream artifacts ({', '.join(missing)}) for episode "
                f"{episode_number} before calling publish_podcast_portal_episode."
            ),
        ).model_dump()

    calendar = AnnualPodcastCalendar.model_validate_json(cal_path.read_text(encoding="utf-8"))
    script = PodcastScript.model_validate_json(script_path.read_text(encoding="utf-8"))
    cover = CoverArtAsset.model_validate_json(cover_path.read_text(encoding="utf-8"))
    audio = AudioAsset.model_validate_json(audio_path.read_text(encoding="utf-8"))
    editorial_eval = EditorialEvalResult.model_validate_json(eval_path.read_text(encoding="utf-8"))

    if not editorial_eval.passed:
        return ToolErrorResponse(
            error_code="EDITORIAL_SELF_EVAL_FAILED",
            message=(
                f"Episode {episode_number} failed editorial self-evaluation "
                f"(score={editorial_eval.overall_score})."
            ),
            recovery_instructions=(
                f"Revise the script to resolve: {editorial_eval.findings}, re-run "
                "evaluate_podcast_script_quality, and then publish."
            ),
            retryable=True,
        ).model_dump()

    cal_entry = next(ep for ep in calendar.episodes if ep.episode_number == episode_number)

    published_ep = PublishedEpisode(
        episode_number=episode_number,
        publish_date=cal_entry.publish_date,
        title=script.title,
        subtitle=script.subtitle,
        latam_focus_region=cal_entry.latam_focus_region,
        industry_vertical=cal_entry.industry_vertical,
        summary=script.summary,
        show_notes=script.show_notes,
        target_duration_minutes=script.target_duration_minutes,
        estimated_duration_minutes=script.estimated_duration_minutes,
        word_count=script.word_count,
        hosts=script.hosts,
        cover_art=cover,
        audio=audio,
        editorial_eval=editorial_eval,
        script_path=f"scripts/episode_{episode_number:02d}.md",
        segments=script.segments,
        published_at=datetime.now(timezone.utc),
    )

    catalog_path = site_dir / "data" / "episodes.json"
    catalog_path.parent.mkdir(parents=True, exist_ok=True)

    existing_eps: dict[int, PublishedEpisode] = {}
    if catalog_path.exists():
        try:
            prev = PodcastPortalCatalog.model_validate_json(catalog_path.read_text(encoding="utf-8"))
            for ep in prev.published_episodes:
                existing_eps[ep.episode_number] = ep
        except Exception:
            existing_eps = {}

    existing_eps[episode_number] = published_ep
    ordered_eps = [existing_eps[k] for k in sorted(existing_eps.keys())]

    catalog = PodcastPortalCatalog(
        podcast_name=calendar.podcast_name,
        tagline="Biweekly Executive Podcast on Enterprise AI, Cloud & Agentic Systems across Latin America",
        generated_at=datetime.now(timezone.utc),
        calendar=calendar,
        published_episodes=ordered_eps,
    )
    catalog_path.write_text(catalog.model_dump_json(indent=2), encoding="utf-8")

    if tool_context is not None and hasattr(tool_context, "state"):
        tool_context.state[f"published_ep_{episode_number:02d}"] = True

    logger.info(
        "episode_published_to_portal",
        episode_number=episode_number,
        total_published=len(ordered_eps),
        catalog_path=str(catalog_path),
    )
    return {
        "status": "ok",
        "episode_number": episode_number,
        "published_episode_count": len(ordered_eps),
        "catalog_path": "site/data/episodes.json",
        "portal_html_path": "site/index.html",
    }
