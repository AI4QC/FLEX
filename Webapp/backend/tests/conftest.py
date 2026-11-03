"""Test fixtures. Every test runs against a throwaway file database."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

# Point the app at a temp database before anything imports the engine.
_TMPDIR = tempfile.TemporaryDirectory()
os.environ["FLEX_DATABASE_URL"] = f"sqlite:///{Path(_TMPDIR.name) / 'test.db'}"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from Webapp.backend.flex_api.db import Base, SessionLocal, engine  # noqa: E402
from Webapp.backend.flex_api.main import app  # noqa: E402
from Webapp.backend.flex_api.models import (  # noqa: E402
    Molecule,
    Reviewer,
    ReviewItem,
    ReviewRound,
)
from Webapp.backend.flex_api.security import hash_password  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _schema() -> Iterator[None]:
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    _TMPDIR.cleanup()


@pytest.fixture()
def session() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def fixture_data(session: Session) -> dict[str, object]:
    """Two reviewers, one admin, one blinded round with two items."""
    for table in (ReviewItem, ReviewRound, Molecule, Reviewer):
        session.query(table).delete()
    session.commit()

    molecules = [
        Molecule(
            analysis_id="mol_0001",
            smiles_canonical="O=C1C=C(C(F)(F)F)C(=O)O1",
            origin="seed",
            electrolyte_family="ether",
            mw=150.0,
            n_fluorine=3,
        ),
        Molecule(
            analysis_id="mol_9999",
            smiles_canonical="O=S1(=O)OCC(F)(F)O1",
            origin="generated",
            electrolyte_family="sulfone",
            mw=142.1,
            n_fluorine=2,
        ),
    ]
    reviewers = [
        Reviewer(handle="reviewer1", password_hash=hash_password("pw-reviewer1"), role="reviewer"),
        Reviewer(handle="reviewer2", password_hash=hash_password("pw-reviewer2"), role="reviewer"),
        Reviewer(handle="boss", password_hash=hash_password("pw-boss"), role="admin"),
    ]
    session.add_all(molecules + reviewers)
    session.flush()

    round_ = ReviewRound(name="round-a", target_id="long_life_li_metal_battery_additive", blinded=True)
    session.add(round_)
    session.flush()
    session.add_all(
        [
            ReviewItem(round_id=round_.id, molecule_id=molecules[0].id, blind_label="B001"),
            ReviewItem(round_id=round_.id, molecule_id=molecules[1].id, blind_label="B002"),
        ]
    )
    session.commit()
    return {"round": "round-a", "labels": ["B001", "B002"]}


def login(client: TestClient, handle: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"handle": handle, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}
