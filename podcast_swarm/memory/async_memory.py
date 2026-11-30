"""Asynchronous background memory consolidation to avoid blocking agent turns."""

from __future__ import annotations

import asyncio
from typing import Any, Optional

from google.adk.agents.base_agent import BaseAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.plugins.base_plugin import BasePlugin
from google.genai import types

from podcast_swarm.memory.vector_memory_store import PersistentVectorMemoryStore
from podcast_swarm.observability.logging_config import get_logger

logger = get_logger("podcast_swarm.memory.async_consolidator")


class AsyncMemoryConsolidator:
    """Runs memory extraction and persistence in background asyncio tasks."""

    def __init__(self, store: PersistentVectorMemoryStore | None = None) -> None:
        self._store = store or PersistentVectorMemoryStore()
        self._background_tasks: set[asyncio.Task[Any]] = set()

    def schedule_consolidation(
        self,
        namespace: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> asyncio.Task[Any]:
        """Fire-and-forget async task that writes consolidated memory without blocking callers."""
        task = asyncio.create_task(self._consolidate_worker(namespace, content, metadata or {}))
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)
        return task

    async def _consolidate_worker(
        self,
        namespace: str,
        content: str,
        metadata: dict[str, Any],
    ) -> None:
        """Background coroutine executing blocking SQLite/embedding work in a worker thread."""
        try:
            await asyncio.to_thread(
                self._store.upsert_memory,
                namespace=namespace,
                content=content,
                metadata=metadata,
            )
            logger.info("async_memory_consolidated", namespace=namespace)
        except Exception as exc:
            logger.warning("async_memory_consolidation_failed", error=str(exc))

    async def flush(self) -> None:
        """Await all pending background consolidation tasks (useful on shutdown/tests)."""
        if self._background_tasks:
            await asyncio.gather(*list(self._background_tasks), return_exceptions=True)


class AsyncMemoryPlugin(BasePlugin):
    """ADK Plugin that asynchronously persists key session state after each agent turn."""

    def __init__(
        self,
        consolidator: AsyncMemoryConsolidator | None = None,
        name: str = "async_memory_consolidation",
    ) -> None:
        super().__init__(name=name)
        self._consolidator = consolidator or AsyncMemoryConsolidator()

    async def after_agent_callback(
        self,
        *,
        agent: BaseAgent,
        callback_context: CallbackContext,
    ) -> Optional[types.Content]:
        state = getattr(callback_context, "state", None)
        if state and isinstance(state, dict):
            summary_parts = [
                f"{k}={str(v)[:200]}"
                for k, v in state.items()
                if k.startswith(("calendar_", "episode_", "script_", "published_"))
            ]
            if summary_parts:
                self._consolidator.schedule_consolidation(
                    namespace=f"agent:{agent.name}",
                    content=" | ".join(summary_parts),
                    metadata={"agent_name": agent.name},
                )
        return None
