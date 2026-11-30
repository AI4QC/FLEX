"""
Password hashing and session handling, standard library only.

scrypt for passwords and opaque random session tokens, rather than passlib plus a
JWT library. Two reasons: no extra dependency to audit, and a server-side session
can be revoked by deleting one row - the property that matters when a reviewer has
to be cut off mid-round. A JWT stays valid until it expires.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_session
from .models import Reviewer, SessionToken

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SALT_BYTES = 16
TOKEN_BYTES = 32

bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    if not password:
        raise ValueError("password must not be empty")
    salt = secrets.token_bytes(SALT_BYTES)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_hex, digest_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n),
            r=int(r),
            p=int(p),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(expected.hex(), digest_hex)


def _hash_token(token: str) -> str:
    # Tokens are stored hashed so a database copy does not hand over live sessions.
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_session(session: Session, reviewer: Reviewer) -> tuple[str, datetime]:
    token = secrets.token_urlsafe(TOKEN_BYTES)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.session_ttl_hours)
    session.add(
        SessionToken(
            token_hash=_hash_token(token), reviewer_id=reviewer.id, expires_at=expires_at
        )
    )
    session.commit()
    return token, expires_at


def revoke_session(session: Session, token: str) -> None:
    row = session.scalar(
        select(SessionToken).where(SessionToken.token_hash == _hash_token(token))
    )
    if row is not None:
        session.delete(row)
        session.commit()


def current_reviewer(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = Depends(get_session),
) -> Reviewer:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="authentication required"
        )
    row = session.scalar(
        select(SessionToken).where(SessionToken.token_hash == _hash_token(credentials.credentials))
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid session"
        )
    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        session.delete(row)
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="session expired"
        )
    if not row.reviewer.may_sign_in:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="account disabled"
        )
    return row.reviewer


def current_admin(reviewer: Reviewer = Depends(current_reviewer)) -> Reviewer:
    if not reviewer.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="admin role required"
        )
    return reviewer
