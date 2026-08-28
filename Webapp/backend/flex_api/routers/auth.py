"""Login, logout, who-am-I, and requesting an account."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

import secrets

from ..config import settings
from ..db import get_session
from ..models import ACTIVE, DISABLED, PENDING, REJECTED, Reviewer
from ..schemas import AccountOut, LoginRequest, LoginResponse, RegisterRequest, ReviewerOut
from ..security import (
    bearer,
    hash_password,
    current_reviewer,
    issue_session,
    revoke_session,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

DENIALS = {
    PENDING: "account is awaiting approval",
    REJECTED: "account request was declined",
    DISABLED: "account disabled",
}


@router.get("/registration")
def registration_status() -> dict[str, bool]:
    """Tell the static frontend whether requesting an account is enabled."""
    return {"enabled": bool(settings.invite_code)}


@router.post("/register", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, session: Session = Depends(get_session)) -> Reviewer:
    """Record a request for an account. It cannot sign in until an admin approves.

    Registration is closed unless an invite code is configured, so a deployment that
    never read the settings does not end up with an open sign-up form in front of
    unpublished data.
    """
    if not settings.invite_code:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="registration is closed"
        )
    # Constant-time: a plain != leaks how much of the code was right through timing.
    if not secrets.compare_digest(payload.invite_code, settings.invite_code):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="invalid invite code"
        )
    taken = session.scalar(select(Reviewer).where(Reviewer.handle == payload.handle))
    if taken is not None:
        # Only reachable with a valid invite code, so this does not hand an
        # anonymous visitor a way to enumerate handles.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="handle is taken")
    account = Reviewer(
        handle=payload.handle,
        display_name=payload.display_name or payload.handle,
        password_hash=hash_password(payload.password),
        role="reviewer",
        status=PENDING,
    )
    session.add(account)
    session.commit()
    session.refresh(account)
    return account


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, session: Session = Depends(get_session)) -> LoginResponse:
    reviewer = session.scalar(select(Reviewer).where(Reviewer.handle == payload.handle))
    # Same error for unknown handle and wrong password, so the response does not
    # tell an attacker which handles exist.
    if reviewer is None or not verify_password(payload.password, reviewer.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid credentials"
        )
    if not reviewer.may_sign_in:
        # Say which of the three it is. "Denied" alone leaves someone waiting on an
        # approval that already happened, or re-applying against a decision.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=DENIALS[reviewer.status]
        )
    token, expires_at = issue_session(session, reviewer)
    return LoginResponse(
        token=token, expires_at=expires_at, handle=reviewer.handle, role=reviewer.role
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = Depends(get_session),
) -> None:
    if credentials is not None:
        revoke_session(session, credentials.credentials)


@router.get("/me", response_model=ReviewerOut)
def me(reviewer: Reviewer = Depends(current_reviewer)) -> Reviewer:
    return reviewer
