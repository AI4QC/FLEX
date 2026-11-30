"""Building a real round out of a published review pool.

The quiet failures here are the ones that would corrupt research data: a blind
label pointing at the wrong molecule, a rerun wiping scores that reviewers had
already entered, or the nominating models leaking onto a card that is supposed to
be blind.
"""

from __future__ import annotations

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from Webapp.backend.flex_api.models import (
    Molecule,
    Reviewer,
    ReviewItem,
    ReviewRound,
    ReviewScore,
)
from Webapp.backend.flex_api.security import hash_password
from Webapp.backend.scripts.ingest_review_round import ingest_round, resolve_molecules

ROUND = "test-round"
REPLACE_ROUND = "second-round-p4"


@pytest.fixture()
def molecules(session: Session) -> list[Molecule]:
    rows = [
        Molecule(analysis_id="mol_a", smiles_canonical="CCF", origin="generated"),
        Molecule(analysis_id="mol_b", smiles_canonical="CCCl", origin="generated"),
    ]
    session.add_all(rows)
    session.commit()
    yield rows
    session.execute(delete(ReviewScore))
    session.execute(delete(ReviewItem))
    session.execute(delete(ReviewRound).where(ReviewRound.name.in_((ROUND, REPLACE_ROUND))))
    session.execute(delete(Reviewer).where(Reviewer.handle == "scorer"))
    session.execute(delete(Molecule).where(Molecule.analysis_id.in_(("mol_a", "mol_b"))))
    session.commit()


def _build(session: Session, **kwargs) -> dict[str, object]:
    items = kwargs.pop("items", [{"blind_id": "R_01", "smiles": "CCF"}, {"blind_id": "R_02", "smiles": "CCCl"}])
    pool = kwargs.pop(
        "pool",
        [
            {"analysis_id": "mol_a", "smiles_canonical": "CCF", "supporting_models": "gpt;claude"},
            {"analysis_id": "mol_b", "smiles_canonical": "CCCl", "supporting_models": "qwen"},
        ],
    )
    resolved = resolve_molecules(items, pool=pool, mapping=kwargs.pop("mapping", None))
    nominators = {
        row["blind_id"]: next(p["supporting_models"] for p in pool if p["analysis_id"] == resolved[row["blind_id"]])
        for row in items
    }
    return ingest_round(
        session,
        name=kwargs.pop("name", ROUND),
        target_id="t",
        items=items,
        analysis_ids=resolved,
        nominators=nominators,
        **kwargs,
    )


class TestResolving:
    def test_a_label_finds_its_molecule_through_smiles(self) -> None:
        """The reviewer file carries structure but not identity; the pool carries
        both. That join is the whole reason this can be ingested at all."""
        resolved = resolve_molecules(
            [{"blind_id": "R_01", "smiles": "CCF"}],
            pool=[{"analysis_id": "mol_a", "smiles_canonical": "CCF"}],
            mapping=None,
        )
        assert resolved == {"R_01": "mol_a"}

    def test_an_explicit_map_wins_when_supplied(self) -> None:
        """How the first round will arrive: labels and scores, no structure."""
        resolved = resolve_molecules(
            [{"blind_id": "B001"}],
            pool=None,
            mapping=[{"blind_id": "B001", "analysis_id": "mol_b"}],
        )
        assert resolved == {"B001": "mol_b"}

    def test_an_unmatched_label_stops_the_run(self) -> None:
        """Half a round is worse than none: the missing labels would look scored."""
        with pytest.raises(SystemExit):
            resolve_molecules(
                [{"blind_id": "R_01", "smiles": "CCBr"}],
                pool=[{"analysis_id": "mol_a", "smiles_canonical": "CCF"}],
                mapping=None,
            )

    def test_a_map_that_misses_a_label_stops_the_run(self) -> None:
        with pytest.raises(SystemExit):
            resolve_molecules(
                [{"blind_id": "B001"}, {"blind_id": "B002"}],
                pool=None,
                mapping=[{"blind_id": "B001", "analysis_id": "mol_a"}],
            )


class TestIngest:
    def test_labels_are_preserved_exactly(self, session: Session, molecules) -> None:
        """Reviewers already hold forms printed with these labels. Regenerating them
        would leave the interface and the paperwork disagreeing."""
        _build(session)
        # Scoped to this round: other tests put their own labels in the same table.
        labels = session.scalars(
            select(ReviewItem.blind_label)
            .join(ReviewRound)
            .where(ReviewRound.name == ROUND)
            .order_by(ReviewItem.blind_label)
        )
        assert list(labels) == ["R_01", "R_02"]

    def test_each_label_points_at_the_molecule_its_structure_names(
        self, session: Session, molecules
    ) -> None:
        _build(session)
        pairs = {
            item.blind_label: item.molecule.smiles_canonical
            for item in session.scalars(
                select(ReviewItem).join(ReviewRound).where(ReviewRound.name == ROUND)
            )
        }
        assert pairs == {"R_01": "CCF", "R_02": "CCCl"}

    def test_nominating_models_are_recorded_for_after_the_unblind(
        self, session: Session, molecules
    ) -> None:
        _build(session)
        item = session.scalar(select(ReviewItem).where(ReviewItem.blind_label == "R_01"))
        assert item.nominated_by == "gpt;claude"

    def test_a_rerun_adds_nothing_and_keeps_the_scores(
        self, session: Session, molecules
    ) -> None:
        """The failure this prevents: rebuilding items orphans every score already
        entered, and a reviewer's afternoon disappears without an error."""
        _build(session)
        item = session.scalar(select(ReviewItem).where(ReviewItem.blind_label == "R_01"))
        scorer = Reviewer(handle="scorer", password_hash=hash_password("x" * 12), role="reviewer")
        session.add(scorer)
        session.flush()
        session.add(ReviewScore(item_id=item.id, reviewer_id=scorer.id, plausibility=4))
        session.commit()

        again = _build(session)
        assert again["items_added"] == 0
        assert again["already_present"] == 2
        assert session.scalar(
            select(ReviewScore.plausibility).where(ReviewScore.item_id == item.id)
        ) == 4

    def test_explicit_replacement_rebuilds_only_that_round(
        self, session: Session, molecules
    ) -> None:
        _build(session, name=REPLACE_ROUND)
        item = session.scalar(
            select(ReviewItem)
            .join(ReviewRound)
            .where(
                ReviewRound.name == REPLACE_ROUND,
                ReviewItem.blind_label == "R_01",
            )
        )
        scorer = Reviewer(handle="scorer", password_hash=hash_password("x" * 12), role="reviewer")
        session.add(scorer)
        session.flush()
        session.add(ReviewScore(item_id=item.id, reviewer_id=scorer.id, plausibility=4))
        session.commit()

        stats = _build(
            session,
            name=REPLACE_ROUND,
            replace=True,
            items=[{"blind_id": "R_NEW", "smiles": "CCF"}],
            pool=[
                {
                    "analysis_id": "mol_a",
                    "smiles_canonical": "CCF",
                    "supporting_models": "gpt",
                }
            ],
        )
        assert stats["items_removed"] == 2
        assert stats["scores_removed"] == 1
        assert stats["items_added"] == 1
        assert session.scalar(select(func.count(ReviewScore.id))) == 0
        labels = session.scalars(
            select(ReviewItem.blind_label)
            .join(ReviewRound)
            .where(ReviewRound.name == REPLACE_ROUND)
        )
        assert list(labels) == ["R_NEW"]

    def test_replacement_cannot_target_another_round(
        self, session: Session, molecules
    ) -> None:
        with pytest.raises(ValueError, match="restricted to second-round-p4"):
            _build(session, replace=True)

    def test_a_molecule_missing_from_the_database_stops_the_run(
        self, session: Session, molecules
    ) -> None:
        with pytest.raises(SystemExit):
            _build(
                session,
                items=[{"blind_id": "R_01", "smiles": "CCF"}],
                pool=[{"analysis_id": "mol_absent", "smiles_canonical": "CCF", "supporting_models": ""}],
            )
