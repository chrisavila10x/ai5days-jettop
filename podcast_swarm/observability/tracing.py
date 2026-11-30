"""OpenTelemetry distributed tracing setup for the LATAM AI Podcast Swarm."""

from __future__ import annotations

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from podcast_swarm.config import SwarmSettings, get_settings

_TRACER_INITIALIZED = False
_IN_MEMORY_EXPORTER: InMemorySpanExporter | None = None


def configure_tracing(
    settings: SwarmSettings | None = None,
    enable_in_memory: bool = False,
) -> trace.Tracer:
    """Initialize OpenTelemetry TracerProvider with OTLP, Cloud Trace, or in-memory exporter.

    Args:
        settings: Optional SwarmSettings override.
        enable_in_memory: When True, attaches an InMemorySpanExporter for unit tests/evals.

    Returns:
        Configured OpenTelemetry Tracer instance.
    """
    global _TRACER_INITIALIZED, _IN_MEMORY_EXPORTER
    cfg = settings or get_settings()

    if not _TRACER_INITIALIZED:
        resource = Resource.create(
            {
                "service.name": cfg.otel_service_name,
                "service.version": "1.0.0",
                "deployment.environment": "cloud" if cfg.google_genai_use_vertexai else "local",
            }
        )
        provider = TracerProvider(resource=resource)

        if cfg.otel_exporter_otlp_endpoint:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

            otlp_exporter: SpanExporter = OTLPSpanExporter(
                endpoint=cfg.otel_exporter_otlp_endpoint
            )
            provider.add_span_processor(BatchSpanProcessor(otlp_exporter))

        if enable_in_memory:
            _IN_MEMORY_EXPORTER = InMemorySpanExporter()
            provider.add_span_processor(SimpleSpanProcessor(_IN_MEMORY_EXPORTER))

        trace.set_tracer_provider(provider)
        _TRACER_INITIALIZED = True
    elif enable_in_memory and _IN_MEMORY_EXPORTER is None:
        provider = trace.get_tracer_provider()
        if isinstance(provider, TracerProvider):
            _IN_MEMORY_EXPORTER = InMemorySpanExporter()
            provider.add_span_processor(SimpleSpanProcessor(_IN_MEMORY_EXPORTER))

    return trace.get_tracer(cfg.otel_service_name)


def get_tracer(name: str = "podcast_swarm") -> trace.Tracer:
    """Return an OpenTelemetry tracer, initializing the provider if needed."""
    if not _TRACER_INITIALIZED:
        configure_tracing()
    return trace.get_tracer(name)


def get_in_memory_exporter() -> InMemorySpanExporter | None:
    """Return the active InMemorySpanExporter (when enabled for testing/verification)."""
    return _IN_MEMORY_EXPORTER
