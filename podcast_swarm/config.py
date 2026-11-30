"""Central configuration and strategic model routing for the LATAM AI Podcast Swarm."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class TaskComplexity(str, Enum):
    """Task complexity tiers used for strategic Gemini model routing."""

    PLANNING_AND_WRITING = "planning_and_writing"
    FAST_STRUCTURED = "fast_structured"
    EVALUATION = "evaluation"
    IMAGE_GENERATION = "image_generation"


class SwarmSettings(BaseSettings):
    """Application settings loaded from environment variables or Secret Manager."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Project paths
    project_root: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent)
    data_dir: Path = Field(default=Path("data"))
    site_dir: Path = Field(default=Path("site"))
    logs_dir: Path = Field(default=Path("logs"))

    # Cloud & Auth
    google_genai_use_vertexai: bool = Field(default=False, alias="GOOGLE_GENAI_USE_VERTEXAI")
    google_cloud_project: str = Field(default="your-gcp-project-id", alias="GOOGLE_CLOUD_PROJECT")
    google_cloud_location: str = Field(default="us-central1", alias="GOOGLE_CLOUD_LOCATION")
    use_secret_manager: bool = Field(default=False, alias="USE_SECRET_MANAGER")
    gemini_api_key_secret_name: str = Field(
        default="gemini-api-key", alias="GEMINI_API_KEY_SECRET_NAME"
    )

    # Strategic Model Routing
    pro_model: str = Field(default="gemini-2.5-pro", alias="PODCAST_PRO_MODEL")
    flash_model: str = Field(default="gemini-2.5-flash", alias="PODCAST_FLASH_MODEL")
    image_model: str = Field(default="imagen-3.0-generate-002", alias="PODCAST_IMAGE_MODEL")

    # Persistence & Memory
    session_db_url: str = Field(
        default="sqlite+aiosqlite:///data/sessions.db", alias="SESSION_DB_URL"
    )
    memory_db_path: Path = Field(default=Path("data/memory_store.db"), alias="MEMORY_DB_PATH")
    use_vertex_memory_bank: bool = Field(default=False, alias="USE_VERTEX_MEMORY_BANK")
    compaction_interval: int = Field(default=4, ge=2, le=50)
    compaction_overlap_size: int = Field(default=1, ge=0, le=10)
    max_context_tokens: int = Field(default=12000, ge=1000)

    # Observability & PII
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO", alias="LOG_LEVEL"
    )
    otel_service_name: str = Field(default="latam-ai-podcast-swarm", alias="OTEL_SERVICE_NAME")
    otel_exporter_otlp_endpoint: str = Field(default="", alias="OTEL_EXPORTER_OTLP_ENDPOINT")
    enable_cloud_dlp: bool = Field(default=False, alias="ENABLE_CLOUD_DLP")

    # Guardrails & Production Caps
    max_episodes_to_generate: int = Field(
        default=2,
        ge=1,
        le=26,
        alias="MAX_EPISODES_TO_GENERATE",
        description="Hard cap on the number of full episode scripts/assets generated per run.",
    )
    auto_approve_publish: bool = Field(default=False, alias="AUTO_APPROVE_PUBLISH")
    synthetic_media_fallback: bool = Field(default=True, alias="SYNTHETIC_MEDIA_FALLBACK")

    def resolve_path(self, relative_or_abs: Path) -> Path:
        """Resolve a path relative to project_root when not already absolute."""
        if relative_or_abs.is_absolute():
            return relative_or_abs
        return (self.project_root / relative_or_abs).resolve()


# Explicit routing rationale documented for observability and code review.
MODEL_ROUTING_POLICY: dict[str, dict[str, str]] = {
    "calendar_planner_agent": {
        "tier": TaskComplexity.PLANNING_AND_WRITING.value,
        "rationale": "Uses Gemini Pro for coherent 26-episode annual editorial arc and regional diversity across LATAM.",
    },
    "scriptwriter_agent": {
        "tier": TaskComplexity.PLANNING_AND_WRITING.value,
        "rationale": "Uses Gemini Pro for nuanced 15-minute conversational scripting (~2,100 words) with accurate pacing.",
    },
    "cover_art_agent": {
        "tier": TaskComplexity.FAST_STRUCTURED.value,
        "rationale": "Uses Gemini Flash for fast visual art direction prompts and structured cover metadata.",
    },
    "editorial_self_eval_agent": {
        "tier": TaskComplexity.EVALUATION.value,
        "rationale": "Uses Gemini Flash for low-latency rubric scoring and policy verification.",
    },
    "producer_publisher_agent": {
        "tier": TaskComplexity.FAST_STRUCTURED.value,
        "rationale": "Uses Gemini Flash for deterministic tool orchestration (TTS, HITL confirmation, portal build).",
    },
    "compaction_summarizer": {
        "tier": TaskComplexity.FAST_STRUCTURED.value,
        "rationale": "Uses Gemini Flash for cost-effective sliding-window session history compaction.",
    },
}


def select_model_for_task(
    complexity: TaskComplexity,
    settings: SwarmSettings | None = None,
) -> str:
    """Route a task to the optimal Gemini model based on complexity and latency/cost trade-offs.

    Args:
        complexity: The TaskComplexity tier of the agent or operation.
        settings: Optional SwarmSettings instance; defaults to environment-backed settings.

    Returns:
        The model identifier string (e.g., 'gemini-2.5-pro' or 'gemini-2.5-flash').
    """
    cfg = settings or get_settings()
    if complexity == TaskComplexity.PLANNING_AND_WRITING:
        return cfg.pro_model
    if complexity == TaskComplexity.IMAGE_GENERATION:
        return cfg.image_model
    return cfg.flash_model


_SETTINGS_SINGLETON: SwarmSettings | None = None


def get_settings() -> SwarmSettings:
    """Return cached SwarmSettings singleton."""
    global _SETTINGS_SINGLETON
    if _SETTINGS_SINGLETON is None:
        _SETTINGS_SINGLETON = SwarmSettings()
    return _SETTINGS_SINGLETON
