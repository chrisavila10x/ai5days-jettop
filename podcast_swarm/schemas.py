"""Strict Pydantic v2 JSON schemas for all tools, agent outputs, and web portal artifacts."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class EpisodeCalendarEntry(BaseModel):
    """Single biweekly episode slot in the 1-year LATAM AI Transformation calendar."""

    model_config = ConfigDict(extra="forbid")

    episode_number: int = Field(..., ge=1, le=26, description="1-based episode index (1..26).")
    publish_date: date = Field(..., description="Scheduled biweekly release date (YYYY-MM-DD).")
    title: str = Field(..., min_length=5, max_length=140, description="Episode title.")
    theme: str = Field(..., min_length=5, max_length=200, description="Core AI transformation theme.")
    latam_focus_region: str = Field(
        ...,
        min_length=3,
        max_length=120,
        description="Primary LATAM country or sub-region spotlighted (e.g., Mexico, Brazil, Andean).",
    )
    industry_vertical: str = Field(
        ...,
        min_length=3,
        max_length=100,
        description="Industry vertical (e.g., FinTech, Retail, Healthcare, AgriTech, Public Sector).",
    )
    key_takeaways: list[str] = Field(
        ...,
        min_length=3,
        max_length=5,
        description="Three to five actionable listener takeaways.",
    )
    target_audience: str = Field(
        ...,
        min_length=5,
        max_length=160,
        description="Target listener persona (e.g., CTOs, CDOs, founders, AI architects).",
    )
    visual_motif: str = Field(
        ...,
        min_length=5,
        max_length=240,
        description="Visual direction seed for the Cover Art Agent.",
    )


class AnnualPodcastCalendar(BaseModel):
    """Complete 1-year biweekly (26-episode) editorial calendar."""

    model_config = ConfigDict(extra="forbid")

    podcast_name: str = Field(
        default="AI Transformation in LATAM",
        description="Official podcast title.",
    )
    cadence: Literal["biweekly"] = Field(
        default="biweekly",
        description="Release cadence (26 episodes across 52 weeks).",
    )
    year: int = Field(..., ge=2025, le=2035, description="Calendar year covered.")
    language: str = Field(
        default="Spanish (LATAM) / Bilingual Tech Terms",
        description="Editorial language specification.",
    )
    editorial_mission: str = Field(
        ...,
        min_length=20,
        max_length=500,
        description="Overarching mission for the annual podcast season.",
    )
    episodes: list[EpisodeCalendarEntry] = Field(
        ...,
        min_length=26,
        max_length=26,
        description="Exactly 26 biweekly episodes covering a full 52-week year.",
    )

    @field_validator("episodes")
    @classmethod
    def validate_unique_episode_numbers(
        cls, episodes: list[EpisodeCalendarEntry]
    ) -> list[EpisodeCalendarEntry]:
        numbers = [ep.episode_number for ep in episodes]
        if numbers != list(range(1, 27)):
            raise ValueError("Episodes must be numbered sequentially from 1 to 26.")
        return episodes


class ScriptSegment(BaseModel):
    """Single timed segment within a 15-minute podcast script."""

    model_config = ConfigDict(extra="forbid")

    segment_id: int = Field(..., ge=1, description="Sequential segment index.")
    segment_name: str = Field(
        ...,
        description="Segment label (e.g., Cold Open, Regional Context, Case Study, Frameworks, Closing).",
    )
    start_timestamp: str = Field(..., pattern=r"^\d{2}:\d{2}$", description="Start MM:SS.")
    end_timestamp: str = Field(..., pattern=r"^\d{2}:\d{2}$", description="End MM:SS.")
    speaker: str = Field(..., min_length=2, max_length=60, description="Speaker role/name.")
    audio_cue: str = Field(
        default="",
        max_length=160,
        description="Optional music sting or sound design cue.",
    )
    dialogue: str = Field(
        ...,
        min_length=40,
        description="Spoken script content for this segment.",
    )


class PodcastScript(BaseModel):
    """Validated 15-minute podcast episode script."""

    model_config = ConfigDict(extra="forbid")

    episode_number: int = Field(..., ge=1, le=26)
    title: str = Field(..., min_length=5, max_length=160)
    subtitle: str = Field(..., min_length=5, max_length=240)
    hosts: list[str] = Field(..., min_length=1, max_length=3)
    target_duration_minutes: int = Field(default=15, ge=12, le=18)
    estimated_duration_minutes: float = Field(..., ge=10.0, le=20.0)
    word_count: int = Field(..., ge=1200, le=3200)
    summary: str = Field(..., min_length=40, max_length=800)
    show_notes: list[str] = Field(..., min_length=3, max_length=8)
    segments: list[ScriptSegment] = Field(..., min_length=4)


class CoverArtAsset(BaseModel):
    """Generated cover art metadata and file paths."""

    model_config = ConfigDict(extra="forbid")

    episode_number: int = Field(..., ge=1, le=26)
    title: str
    image_prompt: str = Field(..., min_length=20, max_length=1000)
    graphic_description: str = Field(
        ...,
        min_length=30,
        max_length=800,
        description="Accessible human-readable visual description displayed on the web portal.",
    )
    color_palette: list[str] = Field(..., min_length=3, max_length=5)
    image_path: str = Field(..., description="Relative path to generated image under site/.")
    generator_backend: Literal["imagen_3", "synthetic_pil_png"] = Field(
        ..., description="Backend used to render the cover art."
    )


class EditorialEvalResult(BaseModel):
    """Automated self-evaluation output from the Editorial Quality Guardrail Agent."""

    model_config = ConfigDict(extra="forbid")

    episode_number: int = Field(..., ge=1, le=26)
    passed: bool = Field(..., description="True when all quality and safety gates pass.")
    overall_score: float = Field(..., ge=0.0, le=100.0)
    duration_fit_ok: bool
    latam_relevance_ok: bool
    pii_and_confidentiality_ok: bool
    findings: list[str] = Field(default_factory=list)


class AudioAsset(BaseModel):
    """Synthesized podcast audio metadata."""

    model_config = ConfigDict(extra="forbid")

    episode_number: int = Field(..., ge=1, le=26)
    audio_path: str = Field(..., description="Relative path to audio file under site/.")
    format: Literal["wav", "mp3"] = Field(default="wav")
    duration_seconds: float = Field(..., gt=0.0)
    sample_rate_hz: int = Field(default=24000)
    synthesis_backend: Literal["google_cloud_tts", "synthetic_pcm_wav"] = Field(...)


class PublishedEpisode(BaseModel):
    """Consolidated episode record rendered on the static Podcast Web Portal."""

    model_config = ConfigDict(extra="forbid")

    episode_number: int = Field(..., ge=1, le=26)
    publish_date: date
    title: str
    subtitle: str
    latam_focus_region: str
    industry_vertical: str
    summary: str
    show_notes: list[str]
    target_duration_minutes: int
    estimated_duration_minutes: float
    word_count: int
    hosts: list[str]
    cover_art: CoverArtAsset
    audio: AudioAsset
    editorial_eval: EditorialEvalResult
    script_path: str
    segments: list[ScriptSegment]
    published_at: datetime


class PodcastPortalCatalog(BaseModel):
    """Top-level JSON manifest consumed by site/index.html."""

    model_config = ConfigDict(extra="forbid")

    podcast_name: str
    tagline: str
    generated_at: datetime
    calendar: AnnualPodcastCalendar
    published_episodes: list[PublishedEpisode] = Field(
        ...,
        max_length=26,
        description="Full episodes published with scripts, cover art, and audio.",
    )


class ToolErrorResponse(BaseModel):
    """Guided error response returned to the LLM instead of raising unhandled exceptions."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["error"] = "error"
    error_code: str = Field(..., description="Machine-readable error category.")
    message: str = Field(..., description="Human-readable summary of what failed.")
    recovery_instructions: str = Field(
        ...,
        description="Actionable instructions guiding the LLM on how to fix or retry.",
    )
    retryable: bool = Field(default=True)
    details: dict[str, Any] = Field(default_factory=dict)
