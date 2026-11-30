"""Cover art generation (Imagen 3 + Pillow fallback) and podcast audio synthesis tools."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from podcast_swarm.config import get_settings
from podcast_swarm.observability.logging_config import get_logger
from podcast_swarm.schemas import AudioAsset, CoverArtAsset, PodcastScript, ToolErrorResponse
from podcast_swarm.security.secrets import get_gemini_api_key

logger = get_logger("podcast_swarm.tools.media")


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6:
        return (26, 115, 232)
    try:
        return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
    except ValueError:
        return (26, 115, 232)


def _render_editorial_cover_png(
    output_path: Path,
    episode_number: int,
    title: str,
    palette: list[str],
) -> None:
    """Render a crisp 1024x1024 editorial podcast cover PNG using Pillow."""
    size = 1024
    c1 = _hex_to_rgb(palette[0] if len(palette) > 0 else "#0B1F3A")
    c2 = _hex_to_rgb(palette[1] if len(palette) > 1 else "#1A73E8")
    c3 = _hex_to_rgb(palette[2] if len(palette) > 2 else "#00BFA5")
    c4 = _hex_to_rgb(palette[3] if len(palette) > 3 else "#F9AB00")

    img = Image.new("RGB", (size, size), c1)
    draw = ImageDraw.Draw(img, "RGBA")

    # Smooth vertical-diagonal gradient backdrop
    for y in range(size):
        t = y / (size - 1)
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (size, y)], fill=(r, g, b, 255))

    # Decorative luminous geometric orbits representing LATAM AI connectivity
    draw.ellipse((540, -120, 1180, 520), fill=(*c3, 60), outline=(*c3, 180), width=4)
    draw.ellipse((-180, 560, 460, 1200), fill=(*c4, 48), outline=(*c4, 170), width=4)
    draw.ellipse((240, 220, 784, 764), outline=(255, 255, 255, 45), width=2)

    # Stylized audio waveform bars in the lower-middle band
    bar_count = 36
    start_x = 112
    bar_w = 14
    gap = 8
    base_y = 660
    for i in range(bar_count):
        phase = (i + episode_number * 3) * 0.45
        amp = int(32 + 95 * abs(math.sin(phase) * math.cos(phase * 0.37)))
        x0 = start_x + i * (bar_w + gap)
        color = c3 if i % 2 == 0 else c4
        draw.rounded_rectangle(
            (x0, base_y - amp, x0 + bar_w, base_y + amp),
            radius=6,
            fill=(*color, 215),
        )

    # Top badge & editorial card frame
    draw.rounded_rectangle(
        (64, 64, size - 64, size - 64),
        radius=36,
        outline=(255, 255, 255, 90),
        width=3,
    )
    draw.rounded_rectangle((108, 108, 410, 170), radius=28, fill=(*c4, 235))

    # Load default or DejaVu font cleanly
    try:
        font_badge = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 28)
        font_show = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 34)
        font_title = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 54)
        font_footer = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 26)
    except OSError:
        font_badge = ImageFont.load_default()
        font_show = font_badge
        font_title = font_badge
        font_footer = font_badge

    draw.text((138, 123), f"EPISODE {episode_number:02d}  |  15 MIN", fill=(11, 20, 36, 255), font=font_badge)
    draw.text((112, 212), "AI TRANSFORMATION IN LATAM", fill=(230, 242, 255, 235), font=font_show)

    # Wrap title into up to 3 clean lines
    words = title.split()
    lines: list[str] = []
    current = ""
    for w in words:
        candidate = f"{current} {w}".strip()
        if len(candidate) <= 24:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = w
    if current:
        lines.append(current)
    for idx, line in enumerate(lines[:3]):
        draw.text((112, 280 + idx * 72), line, fill=(255, 255, 255, 255), font=font_title)

    draw.text(
        (112, 872),
        "Biweekly Executive Podcast  •  Google ADK Multi-Agent Studio",
        fill=(220, 232, 248, 220),
        font=font_footer,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="PNG")


def generate_episode_cover_artwork(
    episode_number: int,
    title: str,
    image_prompt: str,
    graphic_description: str,
    color_palette: list[str],
) -> dict[str, Any]:
    """Generate podcast episode cover artwork and save metadata for the web portal.

    Uses Google Imagen 3 (`google-genai`) when a live API key is configured, and falls back
    deterministically to a high-resolution editorial Pillow PNG (`1024x1024`) when running
    offline or in synthetic evaluation mode.

    Args:
        episode_number: 1-based episode index (must be <= `max_episodes_to_generate`).
        title: Episode title rendered on editorial metadata.
        image_prompt: Detailed visual generation prompt (>=20 characters).
        graphic_description: Accessible Spanish/bilingual visual description shown on the site.
        color_palette: List of 3 to 5 hex color codes (e.g., `["#0B1F3A", "#1A73E8", "#00BFA5"]`).

    Returns:
        A dict with `status="ok"` and serialized `CoverArtAsset`, or a guided `ToolErrorResponse`.
    """
    settings = get_settings()
    if episode_number < 1 or episode_number > settings.max_episodes_to_generate:
        return ToolErrorResponse(
            error_code="EPISODE_CAP_EXCEEDED",
            message=f"Cover art cap exceeded for episode {episode_number}.",
            recovery_instructions=(
                f"Generate cover art only for episodes 1..{settings.max_episodes_to_generate}."
            ),
            retryable=False,
        ).model_dump()

    if len(color_palette) < 3 or len(color_palette) > 5:
        return ToolErrorResponse(
            error_code="INVALID_COLOR_PALETTE",
            message=f"color_palette must have 3-5 hex colors; received {len(color_palette)}.",
            recovery_instructions="Pass 3 to 5 hex strings such as ['#0B1F3A', '#1A73E8', '#00BFA5'].",
        ).model_dump()

    img_dir = settings.resolve_path(settings.site_dir) / "assets" / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    img_file = img_dir / f"episode_{episode_number:02d}_cover.png"
    backend: str = "synthetic_pil_png"

    api_key = get_gemini_api_key(settings)
    if api_key and not settings.synthetic_media_fallback:
        try:
            from google import genai

            client = genai.Client(api_key=api_key)
            result = client.models.generate_images(
                model=settings.image_model,
                prompt=image_prompt,
                config={"number_of_images": 1, "aspect_ratio": "1:1"},
            )
            if result.generated_images:
                img_bytes = result.generated_images[0].image.image_bytes
                img_file.write_bytes(img_bytes)
                backend = "imagen_3"
        except Exception as exc:
            logger.warning("imagen_fallback_triggered", episode_number=episode_number, error=str(exc))

    if backend != "imagen_3":
        _render_editorial_cover_png(img_file, episode_number, title, color_palette)

    asset = CoverArtAsset(
        episode_number=episode_number,
        title=title,
        image_prompt=image_prompt,
        graphic_description=graphic_description,
        color_palette=color_palette,
        image_path=f"assets/images/episode_{episode_number:02d}_cover.png",
        generator_backend=backend,  # type: ignore[arg-type]
    )

    meta_path = settings.resolve_path(settings.data_dir) / f"cover_ep_{episode_number:02d}.json"
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(asset.model_dump_json(indent=2), encoding="utf-8")

    logger.info(
        "cover_art_generated",
        episode_number=episode_number,
        backend=backend,
        image_path=asset.image_path,
    )
    return {"status": "ok", "cover_art": asset.model_dump(mode="json")}


def _synthesize_preview_wav(output_path: Path, episode_number: int, segment_count: int) -> float:
    """Create a clean, pleasant, HTML5-playable PCM WAV podcast audio preview (~18s)."""
    sample_rate = 24000
    duration_seconds = 18.0
    total_frames = int(sample_rate * duration_seconds)

    # Distinct warm pentatonic chord signatures per episode
    base_freqs = [261.63, 329.63, 392.00, 493.88] if episode_number == 1 else [293.66, 369.99, 440.00, 554.37]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "w") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)

        frames = bytearray()
        for i in range(total_frames):
            t = i / sample_rate
            # Intro jingle (0-3s), segment cadence pulse (3-15s), outro sting (15-18s)
            if t < 3.0:
                env = math.sin(math.pi * t / 3.0) * 0.28
                sample = sum(math.sin(2 * math.pi * f * t) for f in base_freqs) / len(base_freqs)
            elif t < 15.0:
                seg_idx = int(((t - 3.0) / 12.0) * max(1, segment_count)) % len(base_freqs)
                f = base_freqs[seg_idx]
                pulse = 0.5 + 0.5 * math.sin(2 * math.pi * 2.5 * t)
                env = 0.16 * pulse
                sample = 0.7 * math.sin(2 * math.pi * f * t) + 0.3 * math.sin(2 * math.pi * (f * 1.5) * t)
            else:
                local_t = t - 15.0
                env = math.sin(math.pi * local_t / 3.0) * 0.25
                sample = sum(math.sin(2 * math.pi * (f * 0.5) * t) for f in base_freqs) / len(base_freqs)

            pcm_val = max(-32767, min(32767, int(sample * env * 32767)))
            frames.extend(struct.pack("<h", pcm_val))

        wav_file.writeframes(bytes(frames))
    return duration_seconds


def synthesize_podcast_episode_audio(
    episode_number: int,
    voice_language_code: str = "es-US",
) -> dict[str, Any]:
    """Synthesize playable podcast audio for a saved episode script.

    Attempts Google Cloud Text-to-Speech when configured in GCP; otherwise generates a
    valid 24kHz PCM WAV audio track with intro/segment/outro musical cues so the web portal
    audio player works end-to-end offline and in CI.

    Args:
        episode_number: 1-based episode index (must have a saved script first).
        voice_language_code: BCP-47 language code for TTS (default 'es-US' for LATAM Spanish).

    Returns:
        A dict with `status="ok"` and serialized `AudioAsset`, or a guided `ToolErrorResponse`.
    """
    settings = get_settings()
    script_path = (
        settings.resolve_path(settings.site_dir) / "scripts" / f"episode_{episode_number:02d}.json"
    )
    if not script_path.exists():
        return ToolErrorResponse(
            error_code="SCRIPT_MISSING_FOR_AUDIO",
            message=f"Cannot synthesize audio: script for episode {episode_number} not found.",
            recovery_instructions=(
                f"Generate and save the script for episode {episode_number} using "
                "save_fifteen_minute_podcast_script before calling synthesize_podcast_episode_audio."
            ),
        ).model_dump()

    script = PodcastScript.model_validate_json(script_path.read_text(encoding="utf-8"))
    audio_dir = settings.resolve_path(settings.site_dir) / "assets" / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    audio_file = audio_dir / f"episode_{episode_number:02d}.wav"
    backend: str = "synthetic_pcm_wav"
    duration_seconds = 18.0

    if not settings.synthetic_media_fallback:
        try:
            from google.cloud import texttospeech  # type: ignore[import-untyped]

            tts_client = texttospeech.TextToSpeechClient()
            spoken_excerpt = "\n".join(seg.dialogue for seg in script.segments)[:4500]
            synthesis_input = texttospeech.SynthesisInput(text=spoken_excerpt)
            voice = texttospeech.VoiceSelectionParams(
                language_code=voice_language_code,
                ssml_gender=texttospeech.SsmlVoiceGender.NEUTRAL,
            )
            audio_config = texttospeech.AudioConfig(
                audio_encoding=texttospeech.AudioEncoding.LINEAR16,
                sample_rate_hertz=24000,
            )
            response = tts_client.synthesize_speech(
                input=synthesis_input, voice=voice, audio_config=audio_config
            )
            audio_file.write_bytes(response.audio_content)
            backend = "google_cloud_tts"
            duration_seconds = float(script.estimated_duration_minutes * 60)
        except Exception as exc:
            logger.warning("tts_fallback_triggered", episode_number=episode_number, error=str(exc))

    if backend != "google_cloud_tts":
        duration_seconds = _synthesize_preview_wav(audio_file, episode_number, len(script.segments))

    asset = AudioAsset(
        episode_number=episode_number,
        audio_path=f"assets/audio/episode_{episode_number:02d}.wav",
        format="wav",
        duration_seconds=duration_seconds,
        sample_rate_hz=24000,
        synthesis_backend=backend,  # type: ignore[arg-type]
    )

    meta_path = settings.resolve_path(settings.data_dir) / f"audio_ep_{episode_number:02d}.json"
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(asset.model_dump_json(indent=2), encoding="utf-8")

    logger.info(
        "audio_synthesized",
        episode_number=episode_number,
        backend=backend,
        duration_seconds=duration_seconds,
    )
    return {"status": "ok", "audio": asset.model_dump(mode="json")}
