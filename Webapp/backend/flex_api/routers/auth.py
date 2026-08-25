"""Login, logout, and who-am-I."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Reviewer
from ..schemas import LoginRequest, LoginResponse, ReviewerOut
from ..security import (
    bearer,
    current_reviewer,
    issue_session,
    revoke_session,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, session: Session = Depends(get_session)) -> LoginResponse:
    reviewer = session.scalar(select(Reviewer).where(Reviewer.handle == payload.handle))
    # Same error for unknown handle and wrong password, so the response does not
    # tell an attacker which handles exist.
    if reviewer is None or not verify_password(payload.password, reviewer.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid credentials"
        )
    if not reviewer.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="account disabled"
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
