"""
Seed a development database so the UI has something to render.

EVERYTHING THIS CREATES IS SYNTHETIC. The round is named with a `demo-` prefix and
its items are molecules sampled from the space, not real model nominations. Do not
read a seeded round as review evidence, and do not run this against a database
that holds real scores - it refuses to if it finds any.

Passwords are generated, printed once, and not stored anywhere else. There are no
hardcoded credentials.

Usage (from repository root):

    python Webapp/backend/scripts/seed_demo.py --dev
"""

from __future__ import annotations

import argparse
import secrets

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from Webapp.backend.flex_api.db import Base, SessionLocal, engine
from Webapp.backend.flex_api.models import (
    Molecule,
    Reviewer,
    ReviewItem,
    ReviewRound,
    ReviewScore,
)
from Webapp.backend.flex_api.security import hash_password

# The five equal reviewers named in LLM_Virtual_Screening/docs/first_round_reference.md.
REVIEWER_HANDLES = ("reviewer1", "reviewer2", "reviewer3", "reviewer4", "reviewer5")
ADMIN_HANDLE = "admin"
ROUND_NAME = "demo-round-01"
N_ITEMS = 20
# Plausible-looking provenance strings. Synthetic, like everything else here.
MODEL_TAGS = ("claude", "gpt", "gemini", "qwen", "minimax")


def ensure_accounts(session: Session) -> dict[str, str]:
    # This is a fresh-demo helper, not an account migration. Public file IDs
    # must never cause parallel accounts to be added to an existing review site.
    if session.scalar(
        select(Reviewer.id).where(
            Reviewer.role == "reviewer", Reviewer.handle.not_in(REVIEWER_HANDLES)
        ).limit(1)
    ) is not None:
        raise SystemExit("database contains other reviewer accounts; use a fresh development database")
    created: dict[str, str] = {}
    for handle, role in [(ADMIN_HANDLE, "admin")] + [(h, "reviewer") for h in REVIEWER_HANDLES]:
        if session.scalar(select(Reviewer).where(Reviewer.handle == handle)) is not None:
            continue
        password = secrets.token_urlsafe(9)
        session.add(
            Reviewer(
                handle=handle,
                display_name=handle,
                password_hash=hash_password(password),
                role=role,
            )
        )
        created[handle] = password
    session.commit()
    return created


def ensure_round(session: Session) -> tuple[ReviewRound, int]:
    round_ = session.scalar(select(ReviewRound).where(ReviewRound.name == ROUND_NAME))
    if round_ is None:
        round_ = ReviewRound(
            name=ROUND_NAME,
            target_id="long_life_li_metal_battery_additive",
            blinded=True,
            is_open=True,
        )
        session.add(round_)
        session.flush()

    existing = session.scalar(
        select(func.count(ReviewItem.id)).where(ReviewItem.round_id == round_.id)
    )
    if existing:
        return round_, 0

    # Spread the sample across the space instead of taking the first N rows, so the
    # demo round is not 20 near-identical molecules from one cluster.
    total = session.scalar(select(func.count(Molecule.id))) or 0
    if total < N_ITEMS:
        raise SystemExit(
            f"only {total} molecules in the database; run ingest.py first"
        )
    step = total // N_ITEMS
    molecules = list(
        session.scalars(select(Molecule).order_by(Molecule.id).limit(N_ITEMS * step))
    )[::step][:N_ITEMS]

    for index, molecule in enumerate(molecules, start=1):
        session.add(
            ReviewItem(
                round_id=round_.id,
                molecule_id=molecule.id,
                blind_label=f"B{index:03d}",
                nominated_by=", ".join(MODEL_TAGS[: (index % 5) + 1]),
            )
        )
    session.commit()
    return round_, len(molecules)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dev",
        action="store_true",
        help="required acknowledgement that this writes synthetic data",
    )
    args = parser.parse_args()
    if not args.dev:
        raise SystemExit("refusing to seed without --dev")

    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        real_scores = session.scalar(select(func.count(ReviewScore.id))) or 0
        if real_scores:
            raise SystemExit(
                f"database already holds {real_scores} review scores; refusing to seed it"
            )

        created = ensure_accounts(session)
        round_, n_items = ensure_round(session)

        print("Seeded SYNTHETIC development data.")
        print(f"  round: {round_.name} (blinded={round_.blinded}, open={round_.is_open})")
        print(f"  items added: {n_items}")
        if created:
            print("  accounts created - these passwords are shown once:")
            for handle, password in created.items():
                print(f"    {handle:<6} {password}")
        else:
            print("  accounts already existed; no passwords changed")
    finally:
        session.close()


if __name__ == "__main__":
    main()
