"""Secure secret management backed by Google Cloud Secret Manager with env fallback.

Never hardcode API keys or credentials in source code. In production (GCP Cloud Run /
Vertex AI Agent Engine), set USE_SECRET_MANAGER=true and grant the workload service
account `roles/secretmanager.secretAccessor`.
"""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Protocol

from podcast_swarm.config import SwarmSettings, get_settings


class SecretProvider(Protocol):
    """Protocol for secret retrieval backends."""

    def get_secret(self, secret_name: str, env_fallback: str | None = None) -> str | None:
        """Retrieve a secret value by logical name."""


class GoogleSecretManagerProvider:
    """Retrieves secrets from Google Cloud Secret Manager with safe local env fallback."""

    def __init__(self, settings: SwarmSettings | None = None) -> None:
        self._settings = settings or get_settings()

    @lru_cache(maxsize=32)
    def get_secret(self, secret_name: str, env_fallback: str | None = None) -> str | None:
        """Fetch a secret from Google Cloud Secret Manager or environment variable.

        Args:
            secret_name: Name of the secret in GCP Secret Manager (e.g., 'gemini-api-key').
            env_fallback: Environment variable name to check when Secret Manager is disabled.

        Returns:
            The secret string if available, or None if unconfigured.
        """
        if self._settings.use_secret_manager:
            try:
                from google.cloud import secretmanager  # type: ignore[import-untyped]

                client = secretmanager.SecretManagerServiceClient()
                resource = (
                    f"projects/{self._settings.google_cloud_project}"
                    f"/secrets/{secret_name}/versions/latest"
                )
                response = client.access_secret_version(request={"name": resource})
                return response.payload.data.decode("utf-8").strip()
            except Exception:
                # Fall through to env variable if Secret Manager is unreachable locally.
                pass

        if env_fallback:
            value = os.environ.get(env_fallback, "").strip()
            if value and not value.startswith("your-"):
                return value
        return None


def get_gemini_api_key(settings: SwarmSettings | None = None) -> str | None:
    """Resolve the Gemini API key via Secret Manager or GOOGLE_API_KEY env var."""
    cfg = settings or get_settings()
    provider = GoogleSecretManagerProvider(cfg)
    return provider.get_secret(cfg.gemini_api_key_secret_name, env_fallback="GOOGLE_API_KEY")
