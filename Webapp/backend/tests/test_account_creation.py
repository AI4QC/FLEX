"""Granting an account is the only way one exists.

There is no registration endpoint, so these flags are the whole surface. What is
checked here is the part that would be quiet and expensive if it broke: a rerun
resetting a live password, or a reviewer arriving with admin rights.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from Webapp.backend.flex_api.models import Reviewer
from Webapp.backend.flex_api.security import verify_password
from Webapp.backend.scripts.ingest import create_account


@pytest.fixture()
def prompt(monkeypatch):
    """Answer both getpass calls with whatever the test queues up."""

    def _install(*answers: str) -> None:
        queued = list(answers)
        monkeypatch.setattr(
            "Webapp.backend.scripts.ingest.getpass.getpass",
            lambda *_a, **_k: queued.pop(0),
        )

    return _install


def test_a_reviewer_is_created_as_a_reviewer(session: Session, prompt) -> None:
    prompt("correct horse", "correct horse")
    create_account(session, "haoxiang", "reviewer")

    account = session.scalar(select(Reviewer).where(Reviewer.handle == "haoxiang"))
    assert account is not None
    assert account.role == "reviewer"
    assert verify_password("correct horse", account.password_hash)
    # The password is stored only as a hash; the plaintext must not survive anywhere.
    assert "correct horse" not in account.password_hash


def test_an_admin_is_still_created_as_an_admin(session: Session, prompt) -> None:
    prompt("pw", "pw")
    create_account(session, "root", "admin")
    assert session.scalar(select(Reviewer).where(Reviewer.handle == "root")).role == "admin"


def test_rerunning_leaves_an_existing_account_untouched(session: Session, prompt) -> None:
    """Re-running the ingest with the same flag is normal. Silently resetting
    someone's password because of it would be the worst reading of the request."""
    prompt("first", "first")
    create_account(session, "gh", "reviewer")
    original = session.scalar(select(Reviewer).where(Reviewer.handle == "gh")).password_hash

    prompt("second", "second")
    create_account(session, "gh", "admin")

    account = session.scalar(select(Reviewer).where(Reviewer.handle == "gh"))
    assert account.password_hash == original
    assert account.role == "reviewer"
    assert verify_password("first", account.password_hash)


def test_a_mistyped_confirmation_creates_nothing(session: Session, prompt) -> None:
    prompt("typed", "mistyped")
    with pytest.raises(SystemExit):
        create_account(session, "nobody", "reviewer")
    assert session.scalar(select(Reviewer).where(Reviewer.handle == "nobody")) is None


def test_an_empty_password_is_refused(session: Session, prompt) -> None:
    """Both prompts match, so the confirmation check passes it through."""
    prompt("", "")
    with pytest.raises(SystemExit):
        create_account(session, "nobody", "reviewer")
    assert session.scalar(select(Reviewer).where(Reviewer.handle == "nobody")) is None


def test_an_unknown_role_is_refused(session: Session, prompt) -> None:
    prompt("pw", "pw")
    with pytest.raises(SystemExit):
        create_account(session, "nobody", "superuser")
    assert session.scalar(select(Reviewer).where(Reviewer.handle == "nobody")) is None


def test_the_display_name_defaults_to_the_handle(session: Session, prompt) -> None:
    prompt("pw", "pw")
    create_account(session, "zlw", "reviewer")
    assert session.scalar(select(Reviewer).where(Reviewer.handle == "zlw")).display_name == "zlw"

    prompt("pw", "pw")
    create_account(session, "why", "reviewer", "Wang Haoyu")
    assert session.scalar(select(Reviewer).where(Reviewer.handle == "why")).display_name == "Wang Haoyu"
