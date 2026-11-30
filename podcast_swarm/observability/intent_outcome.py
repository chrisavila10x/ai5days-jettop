"""Intent vs. Outcome observability plugin with OpenTelemetry span propagation."""

from __future__ import annotations

import time
import uuid
from typing import Any, Optional

from google.adk.agents.base_agent import BaseAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from podcast_swarm.observability.logging_config import get_logger
from podcast_swarm.observability.pii_redactor import redact_structure
from podcast_swarm.observability.tracing import get_tracer

logger = get_logger("podcast_swarm.observability.intent_outcome")


class IntentOutcomeObservabilityPlugin(BasePlugin):
    """ADK Plugin that logs explicit agent Intent before execution and Outcome after.

    Every tool call and agent invocation is wrapped in an OpenTelemetry span and linked
    via a correlation_id so reviewers and monitoring dashboards can audit planned intent
    against actual runtime outcomes.
    """

    def __init__(self, name: str = "intent_outcome_observability") -> None:
        super().__init__(name=name)
        self._tracer = get_tracer("podcast_swarm.plugin")
        self._pending_tools: dict[str, tuple[str, float, trace.Span]] = {}
        self._pending_agents: dict[str, tuple[str, float, trace.Span]] = {}

    async def before_agent_callback(
        self,
        *,
        agent: BaseAgent,
        callback_context: CallbackContext,
    ) -> Optional[types.Content]:
        correlation_id = uuid.uuid4().hex[:12]
        span = self._tracer.start_span(
            f"agent.{agent.name}",
            attributes={
                "agent.name": agent.name,
                "correlation.id": correlation_id,
                "invocation.id": getattr(callback_context, "invocation_id", "unknown"),
            },
        )
        key = f"{agent.name}:{getattr(callback_context, 'invocation_id', 'default')}"
        self._pending_agents[key] = (correlation_id, time.perf_counter(), span)

        logger.info(
            "agent_intent",
            correlation_id=correlation_id,
            agent_name=agent.name,
            intended_action=f"execute_agent:{agent.name}",
            description=getattr(agent, "description", ""),
        )
        return None

    async def after_agent_callback(
        self,
        *,
        agent: BaseAgent,
        callback_context: CallbackContext,
    ) -> Optional[types.Content]:
        key = f"{agent.name}:{getattr(callback_context, 'invocation_id', 'default')}"
        record = self._pending_agents.pop(key, None)
        correlation_id = record[0] if record else "unknown"
        elapsed_ms = round((time.perf_counter() - record[1]) * 1000, 2) if record else 0.0

        if record:
            span = record[2]
            span.set_attribute("duration_ms", elapsed_ms)
            span.set_status(Status(StatusCode.OK))
            span.end()

        logger.info(
            "agent_outcome",
            correlation_id=correlation_id,
            agent_name=agent.name,
            outcome_status="completed",
            duration_ms=elapsed_ms,
        )
        return None

    async def before_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
    ) -> Optional[dict[str, Any]]:
        correlation_id = uuid.uuid4().hex[:12]
        safe_args = redact_structure(tool_args)
        span = self._tracer.start_span(
            f"tool.{tool.name}",
            attributes={
                "tool.name": tool.name,
                "correlation.id": correlation_id,
                "agent.name": getattr(tool_context, "agent_name", "unknown"),
            },
        )
        key = f"{tool.name}:{id(tool_args)}"
        self._pending_tools[key] = (correlation_id, time.perf_counter(), span)

        logger.info(
            "tool_action_intent",
            correlation_id=correlation_id,
            agent_name=getattr(tool_context, "agent_name", "unknown"),
            tool_name=tool.name,
            intended_args_keys=sorted(safe_args.keys()),
            intended_summary=str(safe_args)[:300],
        )
        return None

    async def after_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
        result: dict[str, Any],
    ) -> Optional[dict[str, Any]]:
        key = f"{tool.name}:{id(tool_args)}"
        record = self._pending_tools.pop(key, None)
        correlation_id = record[0] if record else "unknown"
        elapsed_ms = round((time.perf_counter() - record[1]) * 1000, 2) if record else 0.0

        outcome_status = result.get("status", "ok") if isinstance(result, dict) else "ok"
        error_code = result.get("error_code") if isinstance(result, dict) else None

        if record:
            span = record[2]
            span.set_attribute("duration_ms", elapsed_ms)
            span.set_attribute("outcome.status", str(outcome_status))
            if outcome_status == "error":
                span.set_status(Status(StatusCode.ERROR, str(error_code or "tool_error")))
            else:
                span.set_status(Status(StatusCode.OK))
            span.end()

        logger.info(
            "tool_action_outcome",
            correlation_id=correlation_id,
            agent_name=getattr(tool_context, "agent_name", "unknown"),
            tool_name=tool.name,
            outcome_status=outcome_status,
            error_code=error_code,
            duration_ms=elapsed_ms,
        )
        return None
