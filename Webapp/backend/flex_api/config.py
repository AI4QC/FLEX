"""Runtime settings, all overridable by environment variable."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Settings:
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
    # Registration is closed unless an invite code is set. Defaulting to open would
    # mean that deploying this service publicly, without reading the settings, put
    # a public sign-up form in front of unpublished research data.
    #
    # One shared code, handed out off-line. It cannot be revoked for one person
    # without rotating it for everyone, which is the trade for not carrying a table
    # of codes nobody has asked for yet.
    invite_code: str = os.environ.get("FLEX_INVITE_CODE", "")


settings = Settings()
