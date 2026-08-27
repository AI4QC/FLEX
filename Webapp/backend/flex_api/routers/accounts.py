"""Ruling on account requests. Admin only.

Registration records a request; nothing here is automatic. An account that nobody
has ruled on cannot sign in, so the quiet failure this guards against is an
approval that never happens - which is why pending requests are listed first and
carry the date they were made.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import ACTIVE, DISABLED, PENDING, REJECTED, Reviewer, utcnow
from ..schemas import AccountOut
from ..security import current_admin

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


@router.get("", response_model=list[AccountOut])
def list_accounts(
    account_status: str | None = None,
    session: Session = Depends(get_session),
    _: Reviewer = Depends(current_admin),
) -> list[Reviewer]:
    stmt = select(Reviewer)
    if account_status:
        stmt = stmt.where(Reviewer.status == account_status)
    # Pending first, then oldest request first: the one that has been waiting
    # longest is the one most likely to have been forgotten.
    return list(
        session.scalars(
            stmt.order_by((Reviewer.status != PENDING), Reviewer.created_at)
        )
    )


def _rule_on(
    session: Session, handle: str, admin: Reviewer, *, allowed_from: tuple[str, ...], to: str
) -> Reviewer:
    account = session.scalar(select(Reviewer).where(Reviewer.handle == handle))
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown account")
    if account.id == admin.id:
        # An admin disabling themselves can lock the last one out of the service.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="cannot rule on your own account"
        )
    if account.status not in allowed_from:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"account is {account.status}, not {' or '.join(allowed_from)}",
        )
    account.status = to
    account.decided_at = utcnow()
    account.decided_by = admin.handle
    session.commit()
    session.refresh(account)
    return account


@router.post("/{handle}/approve", response_model=AccountOut)
def approve(
    handle: str,
    session: Session = Depends(get_session),
    admin: Reviewer = Depends(current_admin),
) -> Reviewer:
    """Approve a pending request, or restore a disabled account."""
    return _rule_on(session, handle, admin, allowed_from=(PENDING, DISABLED), to=ACTIVE)


@router.post("/{handle}/reject", response_model=AccountOut)
def reject(
    handle: str,
    session: Session = Depends(get_session),
    admin: Reviewer = Depends(current_admin),
) -> Reviewer:
    """Decline a request that has not been approved."""
    return _rule_on(session, handle, admin, allowed_from=(PENDING,), to=REJECTED)


@router.post("/{handle}/disable", response_model=AccountOut)
def disable(
    handle: str,
    session: Session = Depends(get_session),
    admin: Reviewer = Depends(current_admin),
) -> Reviewer:
    """Take access away from an account that has it.

    Distinct from reject: this one was approved and has scores attached, so the
    record should say it was suspended rather than never admitted.
    """
    return _rule_on(session, handle, admin, allowed_from=(ACTIVE,), to=DISABLED)
