"""Structured JSON logging with automatic PII redaction and OpenTelemetry trace linking."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

import structlog
from opentelemetry import trace

from podcast_swarm.config import SwarmSettings, get_settings
from podcast_swarm.observability.pii_redactor import redact_structure


def _inject_otel_trace_context(
    _logger: Any, _method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    """Attach active OpenTelemetry trace_id and span_id to every JSON log record."""
    span = trace.get_current_span()
    ctx = span.get_span_context() if span else None
    if ctx and ctx.is_valid:
        event_dict["trace_id"] = format(ctx.trace_id, "032x")
        event_dict["span_id"] = format(ctx.span_id, "016x")
    else:
        event_dict.setdefault("trace_id", None)
        event_dict.setdefault("span_id", None)
    return event_dict


def _redact_pii_processor(
    _logger: Any, _method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    """Scrub PII from all structured log fields before serialization."""
    return redact_structure(event_dict)


_LOGGING_CONFIGURED = False


def configure_logging(
    settings: SwarmSettings | None = None,
    log_file: Path | None = None,
) -> None:
    """Configure structlog to emit structured JSON logs to stderr and an optional JSONL file."""
    global _LOGGING_CONFIGURED
    cfg = settings or get_settings()
    level = getattr(logging, cfg.log_level, logging.INFO)

    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    target_file = log_file or (cfg.resolve_path(cfg.logs_dir) / "podcast_swarm.jsonl")
    target_file.parent.mkdir(parents=True, exist_ok=True)
    handlers.append(logging.FileHandler(target_file, encoding="utf-8"))

    logging.basicConfig(
        format="%(message)s",
        level=level,
        handlers=handlers,
        force=True,
    )

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _inject_otel_trace_context,
            _redact_pii_processor,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=False,
    )
    _LOGGING_CONFIGURED = True


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Return a structured JSON logger bound to component `name`."""
    if not _LOGGING_CONFIGURED:
        configure_logging()
    return structlog.get_logger(name)
