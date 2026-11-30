"""Ingest a blinded review round from a published review pool.

The default command loads the maintained second-round pool. Existing rounds are
left unchanged unless `--replace` is supplied; replacement is restricted to
`second-round-p4` and is intended for use only after a consistent SQLite backup.

## Two ways a blind label finds its molecule

The second round's reviewer file carries SMILES, so the label resolves by joining
it against the internal pool that carries `analysis_id`. The protocol blinds
origin, model, Prompt and scores - not the structure, which a chemist needs in
order to score anything at all - so the SMILES being there is by design.

The first round's score files carry only the label and the scores. When its
blind map is published, pass it with `--map`: any CSV with `blind_id` and
`analysis_id` columns. Nothing here reconstructs a map that was not supplied.

Usage (from repository root):

    python Webapp/backend/scripts/ingest_review_round.py            # second round
    python Webapp/backend/scripts/ingest_review_round.py \
        --items path/to/first_round_items.csv --map path/to/first_round_map.csv \
        --round first-round --target-id li_metal_additive_v006
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from Webapp.backend.flex_api.db import Base, SessionLocal, engine
from Webapp.backend.flex_api.models import (
    Molecule,
    ReviewItem,
    ReviewRound,
    ReviewScore,
)


ROOT = Path(__file__).resolve().parents[3]
SECOND_ROUND = ROOT / "LLM_Virtual_Screening" / "results" / "second_round"
DEFAULT_ITEMS = SECOND_ROUND / "expert_review" / "p4_molecule_review.csv"
DEFAULT_POOL = SECOND_ROUND / "expert_review" / "p4_review_pool_internal.csv"
DEFAULT_SUMMARY = SECOND_ROUND / "summary.json"


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def resolve_molecules(
    items: list[dict[str, str]],
    *,
    pool: list[dict[str, str]] | None,
    mapping: list[dict[str, str]] | None,
) -> dict[str, str]:
    """blind label -> analysis_id, by explicit map if given, else by SMILES."""
    if mapping is not None:
        table = {row["blind_id"]: row["analysis_id"] for row in mapping}
        missing = [row["blind_id"] for row in items if row["blind_id"] not in table]
        if missing:
            raise SystemExit(f"map does not cover {len(missing)} labels: {missing[:5]}")
        return {row["blind_id"]: table[row["blind_id"]] for row in items}

    if pool is None:
        raise SystemExit("need either --map or a pool to resolve SMILES against")
    by_smiles = {row["smiles_canonical"]: row["analysis_id"] for row in pool}
    resolved: dict[str, str] = {}
    unmatched: list[str] = []
    for row in items:
        smiles = (row.get("smiles") or "").strip()
        if smiles in by_smiles:
            resolved[row["blind_id"]] = by_smiles[smiles]
        else:
            unmatched.append(row["blind_id"])
    if unmatched:
        raise SystemExit(
            f"{len(unmatched)} labels have no SMILES match in the pool: {unmatched[:5]}"
        )
    return resolved


def ingest_round(
    session: Session,
    *,
    name: str,
    target_id: str | None,
    items: list[dict[str, str]],
    analysis_ids: dict[str, str],
    nominators: dict[str, str],
    replace: bool = False,
) -> dict[str, object]:
    if replace and name != "second-round-p4":
        raise ValueError("replacement is restricted to second-round-p4")
    round_ = session.scalar(select(ReviewRound).where(ReviewRound.name == name))
    if round_ is None:
        round_ = ReviewRound(name=name, target_id=target_id, blinded=True, is_open=True)
        session.add(round_)
        session.flush()

    existing = session.scalar(
        select(func.count(ReviewItem.id)).where(ReviewItem.round_id == round_.id)
    )
    if existing and not replace:
        # Re-running the ingest is a normal thing to do. Rebuilding the items would
        # orphan every score already attached to them, so an existing round is left
        # exactly as it is.
        return {"round": name, "items_added": 0, "already_present": existing}

    molecules = {
        molecule.analysis_id: molecule.id
        for molecule in session.scalars(
            select(Molecule).where(Molecule.analysis_id.in_(set(analysis_ids.values())))
        )
    }
    absent = sorted(set(analysis_ids.values()) - set(molecules))
    if absent:
        raise SystemExit(
            f"{len(absent)} molecules are not in the database: {absent[:5]}. "
            "Run ingest.py first."
        )

    scores_removed = 0
    items_removed = 0
    if existing:
        item_ids = select(ReviewItem.id).where(ReviewItem.round_id == round_.id)
        scores_removed = session.execute(
            delete(ReviewScore).where(ReviewScore.item_id.in_(item_ids))
        ).rowcount
        items_removed = session.execute(
            delete(ReviewItem).where(ReviewItem.round_id == round_.id)
        ).rowcount
        round_.target_id = target_id
        round_.blinded = True
        round_.is_open = True
        round_.unblinded_at = None
        session.flush()

    for row in items:
        label = row["blind_id"]
        session.add(
            ReviewItem(
                round_id=round_.id,
                molecule_id=molecules[analysis_ids[label]],
                blind_label=label,
                # Withheld from the blinded card by the shape of BlindReviewItem,
                # revealed only after the round is unblinded.
                nominated_by=nominators.get(label) or None,
            )
        )
    session.commit()
    return {
        "round": name,
        "items_added": len(items),
        "already_present": 0,
        "items_removed": items_removed,
        "scores_removed": scores_removed,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--items", type=Path, default=DEFAULT_ITEMS)
    parser.add_argument("--pool", type=Path, default=DEFAULT_POOL)
    parser.add_argument("--map", type=Path, default=None)
    parser.add_argument("--round", default="second-round-p4")
    parser.add_argument("--target-id", default=None)
    parser.add_argument(
        "--replace",
        action="store_true",
        help="replace an existing second-round-p4 after making a consistent database backup",
    )
    args = parser.parse_args()

    if args.replace and args.round != "second-round-p4":
        raise SystemExit("--replace is restricted to second-round-p4")

    items_path = args.items.resolve()
    pool_path = args.pool.resolve()
    map_path = args.map.resolve() if args.map else None
    items = _read(items_path)
    if not items:
        raise SystemExit(f"{items_path} has no rows")

    pool = _read(pool_path) if map_path is None and pool_path.is_file() else None
    mapping = _read(map_path) if map_path else None
    analysis_ids = resolve_molecules(items, pool=pool, mapping=mapping)
    nominators = (
        {
            row["blind_id"]: next(
                (p["supporting_models"] for p in pool if p["analysis_id"] == analysis_ids[row["blind_id"]]),
                "",
            )
            for row in items
        }
        if pool
        else {}
    )

    target_id = args.target_id
    if target_id is None and DEFAULT_SUMMARY.is_file() and items_path == DEFAULT_ITEMS.resolve():
        target_id = json.loads(DEFAULT_SUMMARY.read_text(encoding="utf-8-sig")).get("campaign_id")

    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        stats = ingest_round(
            session,
            name=args.round,
            target_id=target_id,
            items=items,
            analysis_ids=analysis_ids,
            nominators=nominators,
            replace=args.replace,
        )
        print(f"ingested {items_path.relative_to(ROOT)}")
        for key, value in stats.items():
            print(f"  {key}: {value}")
    finally:
        session.close()


if __name__ == "__main__":
    main()
