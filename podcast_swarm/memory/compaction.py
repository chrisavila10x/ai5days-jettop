"""History compaction utilities and native ADK EventsCompactionConfig factory."""

from __future__ import annotations

from typing import Any

from google.adk.apps.app import EventsCompactionConfig

from podcast_swarm.config import SwarmSettings, get_settings
from podcast_swarm.observability.logging_config import get_logger

logger = get_logger("podcast_swarm.memory.compaction")


def build_adk_compaction_config(settings: SwarmSettings | None = None) -> EventsCompactionConfig:
    """Create the native Google ADK EventsCompactionConfig for context bloat prevention.

    Configures automatic sliding-window compaction with overlap and token thresholds
    so multi-turn podcast production sessions stay fast and bounded.
    """
    cfg = settings or get_settings()
    return EventsCompactionConfig(
        compaction_interval=cfg.compaction_interval,
        overlap_size=cfg.compaction_overlap_size,
        token_threshold=cfg.max_context_tokens,
        event_retention_size=6,
    )


def estimate_token_count(text: str) -> int:
    """Fast heuristic token estimator (~4 chars per token)."""
    return max(1, len(text) // 4)


def compact_conversation_history(
    messages: list[dict[str, Any]],
    max_tokens: int = 4000,
    keep_recent: int = 4,
) -> list[dict[str, Any]]:
    """Compact older conversation turns into a concise digest when exceeding `max_tokens`.

    Preserves the most recent `keep_recent` turns verbatim while summarizing earlier turns
    into a single synthetic system/digest entry so context never overflows.
    """
    total_tokens = sum(estimate_token_count(str(m.get("content", ""))) for m in messages)
    if total_tokens <= max_tokens or len(messages) <= keep_recent:
        return messages

    older = messages[:-keep_recent]
    recent = messages[-keep_recent:]

    bullet_summaries: list[str] = []
    for idx, msg in enumerate(older, start=1):
        role = msg.get("role", "unknown")
        snippet = str(msg.get("content", "")).strip().replace("\n", " ")[:140]
        bullet_summaries.append(f"- Turn {idx} ({role}): {snippet}...")

    digest_msg = {
        "role": "system",
        "content": (
            f"[COMPACTED HISTORY: {len(older)} earlier turns summarized to stay within "
            f"{max_tokens} token budget]\n" + "\n".join(bullet_summaries)
        ),
        "compacted_turns": len(older),
    }

    logger.info(
        "history_compacted",
        original_turns=len(messages),
        compacted_turns=len(older),
        retained_turns=len(recent),
        original_tokens=total_tokens,
        max_tokens=max_tokens,
    )
    return [digest_msg, *recent]
