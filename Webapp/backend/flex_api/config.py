"""Runtime settings, all overridable by environment variable."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # Bind to loopback by default. Exposing this service publicly also exposes
    # unpublished screening data, so it is an explicit decision, never a default.
    host: str = os.environ.get("FLEX_HOST", "127.0.0.1")
    port: int = int(os.environ.get("FLEX_PORT", "8000"))
    database_url: str = os.environ.get(
        "FLEX_DATABASE_URL", f"sqlite:///{REPO_ROOT / 'Webapp' / 'backend' / 'flex.db'}"
    )
    # Any CORS origin must be named explicitly; no wildcard.
    cors_origins: tuple[str, ...] = tuple(
        origin.strip()
        for origin in os.environ.get("FLEX_CORS_ORIGINS", "http://localhost:5173").split(",")
        if origin.strip()
    )
    session_ttl_hours: int = int(os.environ.get("FLEX_SESSION_TTL_HOURS", "12"))
    # Off by default: a reviewer must not be able to read another reviewer's
    # scores, and an unblinded round must be opened deliberately.
    allow_public_registration: bool = _env_bool("FLEX_ALLOW_PUBLIC_REGISTRATION", False)


settings = Settings()
