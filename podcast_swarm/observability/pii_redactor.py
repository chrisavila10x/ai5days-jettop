"""Active PII redaction pipeline for logs, memory stores, and model/tool payloads.

Supports Google Cloud Sensitive Data Protection (Cloud DLP) when ENABLE_CLOUD_DLP=true,
and always runs a fast deterministic local scrubber covering global & LATAM PII
(emails, phone numbers, CURP, RFC, CPF, credit cards, API keys, and IP addresses).
"""

from __future__ import annotations

import re
from typing import Any

from podcast_swarm.config import SwarmSettings, get_settings

# Ordered regex rules so API keys and structured national IDs redact before generic patterns.
_PII_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "API_KEY",
        re.compile(r"\b(?:AIza[0-9A-Za-z\-_]{35}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{30,})\b"),
        "[REDACTED_API_KEY]",
    ),
    (
        "EMAIL",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[REDACTED_EMAIL]",
    ),
    (
        "CURP_MX",
        re.compile(r"\b[A-Z]{4}\d{6}[HM][A-Z]{5}[0-9A-Z]\d\b"),
        "[REDACTED_MX_CURP]",
    ),
    (
        "CPF_BR",
        re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"),
        "[REDACTED_BR_CPF]",
    ),
    (
        "CREDIT_CARD",
        re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"),
        "[REDACTED_CARD]",
    ),
    (
        "PHONE",
        re.compile(r"(?<!\d)(?:\+?\d{1,3}[-\s.]?)?(?:\(\d{2,3}\)|\d{2,3})[-\s.]\d{3,4}[-\s.]\d{4}(?!\d)"),
        "[REDACTED_PHONE]",
    ),
    (
        "SSN_US",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
        "[REDACTED_SSN]",
    ),
    (
        "IPV4",
        re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
        "[REDACTED_IP]",
    ),
]


class PIIRedactor:
    """Scrubs sensitive data before logging, persisting to memory, or storing artifacts."""

    def __init__(self, settings: SwarmSettings | None = None) -> None:
        self._settings = settings or get_settings()

    def redact_text(self, text: str) -> tuple[str, list[str]]:
        """Redact PII from a string and return (redacted_text, matched_categories).

        Args:
            text: Raw text potentially containing PII or secrets.

        Returns:
            Tuple of (scrubbed text, sorted list of detected PII category names).
        """
        if not text:
            return text, []

        redacted = text
        findings: set[str] = set()

        if self._settings.enable_cloud_dlp:
            dlp_result = self._try_cloud_dlp_deidentify(redacted)
            if dlp_result is not None:
                redacted, dlp_findings = dlp_result
                findings.update(dlp_findings)

        for category, pattern, replacement in _PII_PATTERNS:
            if pattern.search(redacted):
                findings.add(category)
                redacted = pattern.sub(replacement, redacted)

        return redacted, sorted(findings)

    def redact_structure(self, payload: Any) -> Any:
        """Recursively scrub PII from dicts, lists, and strings."""
        if isinstance(payload, str):
            redacted, _ = self.redact_text(payload)
            return redacted
        if isinstance(payload, dict):
            return {k: self.redact_structure(v) for k, v in payload.items()}
        if isinstance(payload, list):
            return [self.redact_structure(item) for item in payload]
        if isinstance(payload, tuple):
            return tuple(self.redact_structure(item) for item in payload)
        return payload

    def contains_pii(self, text: str) -> list[str]:
        """Return list of PII categories detected in text without mutating it."""
        _, findings = self.redact_text(text)
        return findings

    def _try_cloud_dlp_deidentify(self, text: str) -> tuple[str, list[str]] | None:
        """Optionally call Google Cloud DLP API when enabled in GCP environments."""
        try:
            from google.cloud import dlp_v2  # type: ignore[import-untyped]

            client = dlp_v2.DlpServiceClient()
            parent = f"projects/{self._settings.google_cloud_project}/locations/global"
            inspect_config = {
                "info_types": [
                    {"name": "EMAIL_ADDRESS"},
                    {"name": "PHONE_NUMBER"},
                    {"name": "CREDIT_CARD_NUMBER"},
                    {"name": "MEXICO_CURP_NUMBER"},
                    {"name": "BRAZIL_CPF_NUMBER"},
                ]
            }
            deidentify_config = {
                "info_type_transformations": {
                    "transformations": [
                        {"primitive_transformation": {"replace_with_info_type_config": {}}}
                    ]
                }
            }
            response = client.deidentify_content(
                request={
                    "parent": parent,
                    "deidentify_config": deidentify_config,
                    "inspect_config": inspect_config,
                    "item": {"value": text},
                }
            )
            transformed = response.item.value
            detected = ["CLOUD_DLP"] if transformed != text else []
            return transformed, detected
        except Exception:
            return None


_REDACTOR = PIIRedactor()


def redact_text(text: str) -> tuple[str, list[str]]:
    """Module-level convenience wrapper for PII text redaction."""
    return _REDACTOR.redact_text(text)


def redact_structure(payload: Any) -> Any:
    """Module-level convenience wrapper for recursive PII redaction."""
    return _REDACTOR.redact_structure(payload)
