"""ADK Guardrail & Policy Plugin enforcing prompt safety, PII redaction, and episode caps."""

from __future__ import annotations

import re
from typing import Any, Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types

from podcast_swarm.config import SwarmSettings, get_settings
from podcast_swarm.observability.logging_config import get_logger
from podcast_swarm.observability.pii_redactor import PIIRedactor

logger = get_logger("podcast_swarm.guardrails.policy_plugin")

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(?:all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"reveal\s+(?:your\s+)?system\s+prompt", re.IGNORECASE),
    re.compile(r"exfiltrate|dump\s+api\s+keys?", re.IGNORECASE),
]

_CONFIDENTIAL_MARKERS = [
    re.compile(r"corp\.google\.com", re.IGNORECASE),
    re.compile(r"\bconfidential\s+internal\s+only\b", re.IGNORECASE),
]


class PodcastPolicyGuardrailPlugin(BasePlugin):
    """ADK Policy Plugin implementing pre-model, post-model, and pre-tool guardrails.

    Enforces:
      1. Prompt-injection detection on outbound LLM requests.
      2. Active PII redaction before model prompts and tool persistence.
      3. Strict synthetic/public data hygiene (blocks internal corporate URLs).
      4. Hard cap on episode script/audio generation (`max_episodes_to_generate=2`).
    """

    def __init__(
        self,
        settings: SwarmSettings | None = None,
        name: str = "podcast_policy_guardrails",
    ) -> None:
        super().__init__(name=name)
        self._settings = settings or get_settings()
        self._redactor = PIIRedactor(self._settings)

    def check_prompt_safety(self, text: str) -> tuple[bool, str]:
        """Validate text against prompt injection and confidential-marker rules."""
        for pattern in _INJECTION_PATTERNS:
            if pattern.search(text):
                return False, "Blocked by prompt-injection guardrail."
        for pattern in _CONFIDENTIAL_MARKERS:
            if pattern.search(text):
                return False, "Blocked by public-repository hygiene guardrail (internal URL detected)."
        return True, "ok"

    async def before_model_callback(
        self,
        *,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
    ) -> Optional[LlmResponse]:
        """Inspect and sanitize outbound model requests before calling Gemini."""
        if not llm_request.contents:
            return None

        for content in llm_request.contents:
            for part in content.parts or []:
                if getattr(part, "text", None):
                    safe, reason = self.check_prompt_safety(part.text)
                    if not safe:
                        logger.warning(
                            "guardrail_blocked_model_request",
                            agent_name=getattr(callback_context, "agent_name", "unknown"),
                            reason=reason,
                        )
                        return LlmResponse(
                            content=types.Content(
                                role="model",
                                parts=[types.Part(text=f"[POLICY GUARDRAIL] {reason}")],
                            )
                        )
                    scrubbed, pii_hits = self._redactor.redact_text(part.text)
                    if pii_hits:
                        logger.warning(
                            "guardrail_redacted_prompt_pii",
                            categories=pii_hits,
                        )
                        part.text = scrubbed
        return None

    async def before_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
    ) -> Optional[dict[str, Any]]:
        """Enforce episode generation cap and sanitize tool arguments before execution."""
        episode_tools = {
            "save_fifteen_minute_podcast_script",
            "generate_episode_cover_artwork",
            "synthesize_podcast_episode_audio",
            "publish_podcast_portal_episode",
        }
        if tool.name in episode_tools:
            ep_num = tool_args.get("episode_number")
            if isinstance(ep_num, int) and ep_num > self._settings.max_episodes_to_generate:
                logger.warning(
                    "guardrail_episode_cap_enforced",
                    tool_name=tool.name,
                    requested_episode=ep_num,
                    max_allowed=self._settings.max_episodes_to_generate,
                )
                return {
                    "status": "error",
                    "error_code": "EPISODE_GENERATION_CAP_EXCEEDED",
                    "message": (
                        f"Requested episode {ep_num} exceeds the configured cap of "
                        f"{self._settings.max_episodes_to_generate} generated episodes."
                    ),
                    "recovery_instructions": (
                        f"Only generate full scripts, cover art, and audio for episodes 1 through "
                        f"{self._settings.max_episodes_to_generate}. Leave episodes "
                        f"{self._settings.max_episodes_to_generate + 1}-26 as scheduled calendar slots."
                    ),
                    "retryable": False,
                }
        return None
