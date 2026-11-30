"""Registration records a request. Only an admin turns one into an account.

The failures worth catching here are the quiet ones: a pending request that can
sign in anyway, a rejected handle that comes back on the next attempt, or a
reviewer who can approve themselves.
"""

from __future__ import annotations

import dataclasses

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from Webapp.backend.flex_api.models import (
    ACTIVE,
    DISABLED,
    PENDING,
    REJECTED,
    Reviewer,
    SessionToken,
)
from Webapp.backend.flex_api.security import hash_password

CODE = "let-me-in-please"
GOOD = {"handle": "newcomer", "password": "a-long-enough-password", "invite_code": CODE}
HANDLES = ("newcomer", "boss", "peer", "waiting", "member", "older", "newer", "other", "xy")


def _with_invite_code(monkeypatch, code: str) -> None:
    """Settings is a frozen dataclass, so swap the whole object rather than a field."""
    from Webapp.backend.flex_api.routers import auth

    monkeypatch.setattr(auth, "settings", dataclasses.replace(auth.settings, invite_code=code))


@pytest.fixture()
def invited(monkeypatch):
    _with_invite_code(monkeypatch, CODE)


@pytest.fixture(autouse=True)
def _clean_accounts(session: Session):
    """Each test starts with no accounts of its own.

    The handles here are reused across tests, and one leaking into the next made a
    404 test pass alone and fail in the suite - which is the shape of failure that
    wastes an afternoon.
    """
    yield
    session.execute(delete(SessionToken))
    session.execute(delete(Reviewer).where(Reviewer.handle.in_(HANDLES)))
    session.commit()


def _account(session: Session, handle: str, role: str, status: str = ACTIVE) -> Reviewer:
    row = Reviewer(
        handle=handle,
        display_name=handle,
        password_hash=hash_password("a-long-enough-password"),
        role=role,
        status=status,
    )
    session.add(row)
    session.commit()
    return row


def _token(client: TestClient, handle: str) -> dict[str, str]:
    r = client.post("/api/auth/login", json={"handle": handle, "password": "a-long-enough-password"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


class TestRegistration:
    def test_registration_capability_matches_invite_configuration(
        self, client: TestClient, monkeypatch
    ) -> None:
        _with_invite_code(monkeypatch, "")
        assert client.get("/api/auth/registration").json() == {"enabled": False}
        _with_invite_code(monkeypatch, CODE)
        assert client.get("/api/auth/registration").json() == {"enabled": True}

    def test_handle_is_casefolded_for_registration_and_login(
        self, client: TestClient, session: Session, invited
    ) -> None:
        created = client.post("/api/auth/register", json={**GOOD, "handle": "NewComer"})
        assert created.status_code == 201
        assert created.json()["handle"] == "newcomer"
        account = session.scalar(select(Reviewer).where(Reviewer.handle == "newcomer"))
        account.status = ACTIVE
        session.commit()
        assert client.post(
            "/api/auth/login",
            json={"handle": "NEWCOMER", "password": GOOD["password"]},
        ).status_code == 200

    def test_registration_is_closed_when_no_invite_code_is_configured(
        self, client: TestClient, monkeypatch
    ) -> None:
        """The default. Deploying without reading the settings must not put an open
        sign-up form in front of unpublished data."""
        _with_invite_code(monkeypatch, "")
        assert client.post("/api/auth/register", json=GOOD).status_code == 403

    def test_a_wrong_invite_code_is_refused(self, client: TestClient, invited) -> None:
        bad = {**GOOD, "invite_code": "guessed"}
        assert client.post("/api/auth/register", json=bad).status_code == 403

    def test_a_request_arrives_pending_and_cannot_sign_in(
        self, client: TestClient, session: Session, invited
    ) -> None:
        created = client.post("/api/auth/register", json=GOOD)
        assert created.status_code == 201
        assert created.json()["status"] == PENDING

        denied = client.post(
            "/api/auth/login", json={"handle": "newcomer", "password": GOOD["password"]}
        )
        assert denied.status_code == 403
        # The reason is named: otherwise someone waits on an approval that happened.
        assert "awaiting approval" in denied.json()["detail"]

    def test_a_short_password_is_refused(self, client: TestClient, invited) -> None:
        assert client.post("/api/auth/register", json={**GOOD, "password": "short"}).status_code == 422

    def test_a_two_character_handle_is_accepted(self, client: TestClient, invited) -> None:
        assert client.post("/api/auth/register", json={**GOOD, "handle": "xy"}).status_code == 201

    def test_a_one_character_handle_is_refused(self, client: TestClient, invited) -> None:
        assert client.post("/api/auth/register", json={**GOOD, "handle": "x"}).status_code == 422

    def test_a_taken_handle_is_refused(self, client: TestClient, session: Session, invited) -> None:
        _account(session, "newcomer", "reviewer")
        assert client.post("/api/auth/register", json=GOOD).status_code == 409

    def test_a_request_never_arrives_as_an_admin(
        self, client: TestClient, session: Session, invited
    ) -> None:
        client.post("/api/auth/register", json={**GOOD, "role": "admin"})
        assert session.scalar(select(Reviewer).where(Reviewer.handle == "newcomer")).role == "reviewer"


class TestRuling:
    def test_only_an_admin_may_see_or_rule(self, client: TestClient, session: Session) -> None:
        _account(session, "boss", "admin")
        _account(session, "peer", "reviewer")
        _account(session, "waiting", "reviewer", PENDING)

        assert client.get("/api/accounts").status_code == 401
        assert client.get("/api/accounts", headers=_token(client, "peer")).status_code == 403
        assert (
            client.post("/api/accounts/waiting/approve", headers=_token(client, "peer")).status_code
            == 403
        )
        assert client.get("/api/accounts", headers=_token(client, "boss")).status_code == 200

    def test_approving_lets_the_account_in_and_records_who_decided(
        self, client: TestClient, session: Session
    ) -> None:
        _account(session, "boss", "admin")
        _account(session, "waiting", "reviewer", PENDING)
        headers = _token(client, "boss")

        approved = client.post("/api/accounts/waiting/approve", headers=headers)
        assert approved.status_code == 200
        assert approved.json()["status"] == ACTIVE
        assert approved.json()["decided_by"] == "boss"
        assert approved.json()["decided_at"] is not None
        assert _token(client, "waiting")

    def test_a_rejected_handle_stays_rejected(
        self, client: TestClient, session: Session
    ) -> None:
        """Rejection is a decision, not a bounce. Re-applying must not clear it."""
        _account(session, "boss", "admin")
        _account(session, "waiting", "reviewer", PENDING)
        headers = _token(client, "boss")

        assert client.post("/api/accounts/waiting/reject", headers=headers).json()["status"] == REJECTED
        denied = client.post(
            "/api/auth/login", json={"handle": "waiting", "password": "a-long-enough-password"}
        )
        assert denied.status_code == 403
        assert "declined" in denied.json()["detail"]
        # Approving is still possible, but only through an admin - not by re-registering.
        assert client.post("/api/accounts/waiting/approve", headers=headers).status_code == 409

    def test_disable_is_not_reject(self, client: TestClient, session: Session) -> None:
        """An account that was approved and has scores should read as suspended,
        not as one that was never admitted."""
        _account(session, "boss", "admin")
        _account(session, "member", "reviewer")
        headers = _token(client, "boss")

        assert client.post("/api/accounts/member/disable", headers=headers).json()["status"] == DISABLED
        assert client.post("/api/accounts/member/reject", headers=headers).status_code == 409
        assert client.post("/api/accounts/member/approve", headers=headers).json()["status"] == ACTIVE

    def test_an_admin_cannot_rule_on_themselves(
        self, client: TestClient, session: Session
    ) -> None:
        """Otherwise the last admin can lock everyone out of the service."""
        _account(session, "boss", "admin")
        headers = _token(client, "boss")
        assert client.post("/api/accounts/boss/disable", headers=headers).status_code == 409

    def test_pending_requests_are_listed_first_and_oldest_first(
        self, client: TestClient, session: Session
    ) -> None:
        """The one waiting longest is the one most likely to have been forgotten."""
        _account(session, "boss", "admin")
        _account(session, "older", "reviewer", PENDING)
        _account(session, "newer", "reviewer", PENDING)

        listed = client.get("/api/accounts", headers=_token(client, "boss")).json()
        assert [a["handle"] for a in listed[:2]] == ["older", "newer"]
        assert listed[-1]["handle"] == "boss"

    def test_an_unknown_handle_is_a_404(self, client: TestClient, session: Session) -> None:
        _account(session, "boss", "admin")
        assert (
            client.post("/api/accounts/ghost/approve", headers=_token(client, "boss")).status_code
            == 404
        )


class TestRoles:
    """A project wants two or three admins, and creating the second one should not
    require a shell on the server."""

    def test_an_admin_can_promote_an_active_reviewer(
        self, client: TestClient, session: Session
    ) -> None:
        _account(session, "boss", "admin")
        _account(session, "peer", "reviewer")
        headers = _token(client, "boss")

        promoted = client.post("/api/accounts/peer/promote", headers=headers)
        assert promoted.status_code == 200
        assert promoted.json()["role"] == "admin"
        assert promoted.json()["decided_by"] == "boss"
        # And the new admin can now do admin things.
        assert client.get("/api/accounts", headers=_token(client, "peer")).status_code == 200

    def test_nobody_changes_their_own_role(self, client: TestClient, session: Session) -> None:
        """This is also what stops the service losing its last admin: dropping active
        admins to zero means acting on the last one, who by then is the only admin
        who can authenticate - so the act would have to be on themselves."""
        _account(session, "boss", "admin")
        _account(session, "peer", "admin")
        assert client.post("/api/accounts/boss/demote", headers=_token(client, "boss")).status_code == 409
        assert client.post("/api/accounts/boss/disable", headers=_token(client, "boss")).status_code == 409

    def test_a_pending_request_cannot_be_given_a_role(
        self, client: TestClient, session: Session
    ) -> None:
        """Approving and granting a role are two decisions, in that order."""
        _account(session, "boss", "admin")
        _account(session, "waiting", "reviewer", PENDING)
        refused = client.post("/api/accounts/waiting/promote", headers=_token(client, "boss"))
        assert refused.status_code == 409
        assert "approve it before" in refused.json()["detail"]

    def test_a_reviewer_cannot_promote_anyone(
        self, client: TestClient, session: Session
    ) -> None:
        _account(session, "boss", "admin")
        _account(session, "peer", "reviewer")
        _account(session, "member", "reviewer")
        assert (
            client.post("/api/accounts/member/promote", headers=_token(client, "peer")).status_code
            == 403
        )
