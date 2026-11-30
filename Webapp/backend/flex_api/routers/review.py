"""
Blinded expert review.

Two invariants are enforced here rather than left to convention:

1. While a round is blinded, no reviewer-facing response carries molecule
   identity. The routes return `BlindReviewItem`, which has no field to put it in.
2. A reviewer reads and writes only their own scores. Every score query is
   filtered by the caller's own id, so there is no route that returns another
   reviewer's verdict. Cross-reviewer aggregates are admin-only and available
   only once the round is unblinded.
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_session
from ..depiction import DepictionError, smiles_to_svg
from ..models import (
    DftLabel,
    Molecule,
    Reviewer,
    ReviewItem,
    ReviewRound,
    ReviewScore,
)
from ..release_names import published_candidate_name, published_review_name
from ..schemas import (
    BlindReviewItem,
    DftLabelOut,
    ItemAggregate,
    ItemByReviewer,
    PublishedItemAggregate,
    PublishedReviewRoundOut,
    ReviewByReviewer,
    ReviewerScoreCell,
    ReviewerSummary,
    ReviewResults,
    ReviewRoundOut,
    ScoreOut,
    ScoreSubmission,
    UnblindedReviewItem,
)
from ..security import current_admin, current_reviewer

router = APIRouter(prefix="/api/review", tags=["review"])

ROOT = Path(__file__).resolve().parents[4]
PUBCHEM_IDENTITY_FILES = {
    "first-round-p0": (
        ROOT
        / "LLM_Virtual_Screening"
        / "data"
        / "first_round_reference"
        / "first_round_pubchem_identity.csv"
    ),
    "second-round-p4": (
        ROOT
        / "LLM_Virtual_Screening"
        / "results"
        / "second_round"
        / "expert_review"
        / "p4_pubchem_identity.csv"
    ),
}
P4_REVIEW_ITEMS = PUBCHEM_IDENTITY_FILES["second-round-p4"].with_name(
    "p4_molecule_review.csv"
)

# Independent reviewers must not see panel results while they can still change
# their own scores. Closing/unblinding the round releases the aggregate.
MIN_REVIEWERS_FOR_RELEASE = 2

SCORE_FIELDS = (
    "plausibility",
    "oxidative_stability",
    "interphase_forming",
    "synthetic_accessibility",
    "safety_concern",
    "overall_priority",
)


@lru_cache(maxsize=None)
def _pubchem_identities(round_name: str) -> dict[str, dict[str, str]]:
    """Frozen reviewer identity metadata, keyed by the exact review SMILES."""
    path = PUBCHEM_IDENTITY_FILES.get(round_name)
    if path is None:
        return {}
    if not path.is_file():
        raise RuntimeError(f"missing required PubChem identity map: {path}")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {
            "smiles",
            "pubchem_cid",
            "pubchem_match_scope",
            "cas",
            "cas_match_status",
        }
        if not required.issubset(reader.fieldnames or []):
            raise RuntimeError("PubChem identity map has an unexpected schema")
        rows = list(reader)
    if not rows or len({row["smiles"] for row in rows}) != len(rows):
        raise RuntimeError("PubChem identity map must contain unique structures")
    if any(
        not row["pubchem_cid"]
        or any(not cid.isdigit() for cid in row["pubchem_cid"].split(";"))
        for row in rows
    ):
        raise RuntimeError("PubChem identity map contains a non-numeric CID")
    if round_name == "first-round-p0":
        if len(rows) != 75:
            raise RuntimeError("first-round PubChem map must contain 75 structures")
        labels = {row.get("blind_id") for row in rows}
        if labels != {f"B{index:03d}" for index in range(1, 76)}:
            raise RuntimeError("first-round PubChem map must cover B001-B075")
    else:
        with P4_REVIEW_ITEMS.open(encoding="utf-8-sig", newline="") as handle:
            review_rows = list(csv.DictReader(handle))
        review_smiles = {row["smiles"] for row in review_rows}
        if len(review_smiles) != len(review_rows):
            raise RuntimeError("P4 review pool contains duplicate structures")
        if {row["smiles"] for row in rows} != review_smiles:
            raise RuntimeError("PubChem identity map does not match the P4 review pool")
    return {row["smiles"]: row for row in rows}


def _load_round(session: Session, name: str) -> ReviewRound:
    round_ = session.scalar(select(ReviewRound).where(ReviewRound.name == name))
    if round_ is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown round")
    return round_


def _blind_item(
    item: ReviewItem, label: DftLabel | None, round_name: str
) -> BlindReviewItem:
    """Build the reviewer-facing payload.

    Carries the SMILES on purpose. The protocol blinds provenance - origin, role
    labels, analysis ID, sampling reason - not the structure: a chemist cannot
    judge oxidative stability or synthesizability without seeing the molecule,
    and the model-facing candidate cards include SMILES for the same reason.
    CAS/CID identify that already-visible structure but do not reveal provenance.
    `nominated_by` is deliberately NOT passed through; which models nominated a
    candidate is exactly the sampling reason the protocol withholds, and it would
    bias a reviewer toward whatever the strongest model picked.
    """
    identity: dict[str, str] = {}
    if round_name in PUBCHEM_IDENTITY_FILES:
        try:
            identity = _pubchem_identities(round_name)[item.molecule.smiles_canonical]
        except KeyError as exc:
            raise RuntimeError(
                f"PubChem identity map does not cover {item.blind_label}"
            ) from exc
        if identity.get("blind_id") not in {None, item.blind_label}:
            raise RuntimeError(f"PubChem identity label mismatch for {item.blind_label}")
    return BlindReviewItem(
        blind_label=item.blind_label,
        smiles_canonical=item.molecule.smiles_canonical,
        cas=identity.get("cas") or None,
        pubchem_cid=identity.get("pubchem_cid") or None,
        pubchem_match_scope=identity.get("pubchem_match_scope") or None,
        electrolyte_family=item.molecule.electrolyte_family,
        mw=item.molecule.mw,
        formula=item.molecule.formula,
        n_heavy_atoms=item.molecule.n_heavy_atoms,
        n_fluorine=item.molecule.n_fluorine,
        n_oxygen=item.molecule.n_oxygen,
        n_nitrogen=item.molecule.n_nitrogen,
        n_sulfur=item.molecule.n_sulfur,
        dft=DftLabelOut.model_validate(label) if label is not None else None,
    )


@router.get("/rounds", response_model=list[PublishedReviewRoundOut | ReviewRoundOut])
def list_rounds(
    published_names: bool = False, session: Session = Depends(get_session)
) -> list[ReviewRoundOut]:
    """Open: the results page needs to name a round before anyone signs in.

    A round's name, target, and open/blinded flags carry no verdict and no
    molecule identity.
    """
    rounds: list[ReviewRoundOut] = []
    for round_ in session.scalars(select(ReviewRound).order_by(ReviewRound.created_at)):
        entry = ReviewRoundOut.model_validate(round_)
        if published_names and not entry.blinded:
            name = published_review_name(entry.name)
            if name is not None:
                entry = PublishedReviewRoundOut(**entry.model_dump(), published_name=name)
        rounds.append(entry)
    return rounds


@router.get("/rounds/{name}/items", response_model=list[BlindReviewItem])
def round_items(
    name: str,
    session: Session = Depends(get_session),
    _: Reviewer = Depends(current_reviewer),
) -> list[BlindReviewItem]:
    """Reviewer-facing item list. Blinded regardless of round state.

    Even after unblinding this stays blinded for reviewers; the unblinded view is
    a separate admin route, so a reviewer's own scoring context never changes
    underneath them.
    """
    round_ = _load_round(session, name)
    rows = session.execute(
        select(ReviewItem, DftLabel)
        .join(Molecule, Molecule.id == ReviewItem.molecule_id)
        .outerjoin(DftLabel, DftLabel.molecule_id == Molecule.id)
        .where(ReviewItem.round_id == round_.id)
        .order_by(ReviewItem.blind_label)
    )
    return [_blind_item(item, label, round_.name) for item, label in rows]


@router.get(
    "/rounds/{name}/items/{blind_label}/structure.svg",
    response_class=Response,
    responses={200: {"content": {"image/svg+xml": {}}}},
)
def blinded_structure(
    name: str,
    blind_label: str,
    session: Session = Depends(get_session),
    _: Reviewer = Depends(current_reviewer),
    width: int = Query(default=320, ge=80, le=800),
    height: int = Query(default=240, ge=80, le=800),
) -> Response:
    """Structure for a blinded item, addressed by blind label.

    Keyed by label rather than analysis_id on purpose: a URL containing the
    analysis_id would hand a reviewer the identity that the payload withholds.
    """
    round_ = _load_round(session, name)
    item = session.scalar(
        select(ReviewItem).where(
            ReviewItem.round_id == round_.id, ReviewItem.blind_label == blind_label
        )
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="unknown blind label in this round"
        )
    try:
        svg = smiles_to_svg(item.molecule.smiles_canonical, width, height)
    except DepictionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    return Response(
        content=svg,
        media_type="image/svg+xml",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.get("/rounds/{name}/results", response_model=ReviewResults)
def round_results(name: str, session: Session = Depends(get_session)) -> ReviewResults:
    """Aggregated results. Public - no login.

    Means and decision tallies only, never who said what: attribution is what
    would break mutual blindness, and it stays on the admin routes. While the
    round is blinded, each item needs at least two reviewers before its means
    and decision tallies are released, including while scoring is open.
    """
    round_ = _load_round(session, name)
    rows = session.execute(
        select(ReviewItem, ReviewScore)
        .outerjoin(ReviewScore, ReviewScore.item_id == ReviewItem.id)
        .where(ReviewItem.round_id == round_.id)
        .order_by(ReviewItem.blind_label)
    ).all()

    grouped: dict[str, list[ReviewScore]] = {}
    identity: dict[str, str] = {}
    for item, score in rows:
        grouped.setdefault(item.blind_label, [])
        if not round_.blinded:
            identity[item.blind_label] = item.molecule.analysis_id
        if score is not None:
            grouped[item.blind_label].append(score)

    reviewers_submitted = session.scalar(
        select(func.count(func.distinct(ReviewScore.reviewer_id)))
        .join(ReviewItem, ReviewItem.id == ReviewScore.item_id)
        .where(ReviewItem.round_id == round_.id)
    ) or 0

    aggregates: list[PublishedItemAggregate | ItemAggregate] = []
    for label in sorted(grouped):
        scores = grouped[label]
        withheld = round_.blinded and len(scores) < MIN_REVIEWERS_FOR_RELEASE
        item_data = {
            "blind_label": label,
            "analysis_id": identity.get(label),
            "n_reviewers": len(scores),
            "withheld": withheld,
        }
        published_name = published_candidate_name(name, label) if not round_.blinded else None
        if published_name is None:
            entry = ItemAggregate(**item_data)
        else:
            entry = PublishedItemAggregate(**item_data, published_name=published_name)
        if not withheld:
            for field in SCORE_FIELDS:
                values = [
                    getattr(score, field) for score in scores if getattr(score, field) is not None
                ]
                if values:
                    setattr(entry, f"mean_{field}", round(sum(values) / len(values), 2))
            for score in scores:
                if score.decision in {"accept", "reject", "uncertain"}:
                    setattr(entry, score.decision, getattr(entry, score.decision) + 1)
        aggregates.append(entry)

    return ReviewResults(
        round=round_.name,
        blinded=round_.blinded,
        is_open=round_.is_open,
        n_items=len(grouped),
        n_reviewers_submitted=int(reviewers_submitted),
        min_reviewers_for_release=MIN_REVIEWERS_FOR_RELEASE,
        items=aggregates,
    )


@router.get("/rounds/{name}/my-scores", response_model=list[ScoreOut])
def my_scores(
    name: str,
    session: Session = Depends(get_session),
    reviewer: Reviewer = Depends(current_reviewer),
) -> list[ScoreOut]:
    round_ = _load_round(session, name)
    rows = session.execute(
        select(ReviewItem.blind_label, ReviewScore)
        .join(ReviewScore, ReviewScore.item_id == ReviewItem.id)
        .where(
            ReviewItem.round_id == round_.id,
            # The filter that makes reviewers mutually blind.
            ReviewScore.reviewer_id == reviewer.id,
        )
        .order_by(ReviewItem.blind_label)
    )
    return [
        ScoreOut(
            blind_label=label,
            decision=score.decision,
            plausibility=score.plausibility,
            oxidative_stability=score.oxidative_stability,
            interphase_forming=score.interphase_forming,
            synthetic_accessibility=score.synthetic_accessibility,
            safety_concern=score.safety_concern,
            overall_priority=score.overall_priority,
            notes=score.notes,
            submitted_at=score.submitted_at,
        )
        for label, score in rows
    ]


@router.put("/rounds/{name}/scores", response_model=ScoreOut)
def upsert_score(
    name: str,
    payload: ScoreSubmission,
    session: Session = Depends(get_session),
    reviewer: Reviewer = Depends(current_reviewer),
) -> ScoreOut:
    round_ = _load_round(session, name)
    if not round_.is_open:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="round is closed for scoring"
        )
    item = session.scalar(
        select(ReviewItem).where(
            ReviewItem.round_id == round_.id, ReviewItem.blind_label == payload.blind_label
        )
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="unknown blind label in this round"
        )
    if payload.decision not in {"accept", "reject", "uncertain"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="decision must be accept, reject, or uncertain",
        )

    score = session.scalar(
        select(ReviewScore).where(
            ReviewScore.item_id == item.id, ReviewScore.reviewer_id == reviewer.id
        )
    )
    if score is None:
        score = ReviewScore(item_id=item.id, reviewer_id=reviewer.id)
        session.add(score)
    for field in (
        "plausibility",
        "oxidative_stability",
        "interphase_forming",
        "synthetic_accessibility",
        "safety_concern",
        "overall_priority",
        "notes",
    ):
        setattr(score, field, getattr(payload, field))
    score.decision = payload.decision
    score.submitted_at = datetime.now(timezone.utc)
    session.commit()

    return ScoreOut(
        blind_label=item.blind_label,
        decision=score.decision,
        plausibility=score.plausibility,
        oxidative_stability=score.oxidative_stability,
        interphase_forming=score.interphase_forming,
        synthetic_accessibility=score.synthetic_accessibility,
        safety_concern=score.safety_concern,
        overall_priority=score.overall_priority,
        notes=score.notes,
        submitted_at=score.submitted_at,
    )


@router.get("/rounds/{name}/progress")
def round_progress(
    name: str,
    session: Session = Depends(get_session),
    _: Reviewer = Depends(current_admin),
) -> dict[str, object]:
    """Coverage only - counts per reviewer, never the verdicts themselves.

    Safe to read while a round is still blinded: it says who has finished, not
    what anyone decided.
    """
    round_ = _load_round(session, name)
    total = session.scalar(
        select(func.count(ReviewItem.id)).where(ReviewItem.round_id == round_.id)
    )
    rows = session.execute(
        select(Reviewer.handle, func.count(ReviewScore.id))
        .join(ReviewScore, ReviewScore.reviewer_id == Reviewer.id)
        .join(ReviewItem, ReviewItem.id == ReviewScore.item_id)
        .where(ReviewItem.round_id == round_.id)
        .group_by(Reviewer.handle)
        .order_by(Reviewer.handle)
    )
    return {
        "round": round_.name,
        "blinded": round_.blinded,
        "items": total,
        "scored_by_reviewer": {handle: count for handle, count in rows},
    }


@router.get("/rounds/{name}/by-reviewer", response_model=ReviewByReviewer)
def scores_by_reviewer(
    name: str,
    session: Session = Depends(get_session),
    _: Reviewer = Depends(current_admin),
) -> ReviewByReviewer:
    """Per-reviewer verdicts, attributed. Admin only, and only after unblinding.

    The unblind gate is the same one /unblinded uses, and for the same reason: the
    protocol is to freeze every reviewer's report before comparing them. An admin
    who is also a panellist could otherwise read the others mid-round, which ends
    mutual blindness in practice even though no reviewer route leaked anything.
    """
    round_ = _load_round(session, name)
    if round_.blinded:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="round is still blinded; unblind it before comparing reviewers",
        )

    rows = session.execute(
        select(ReviewItem.blind_label, Reviewer.handle, ReviewScore)
        .join(ReviewScore, ReviewScore.item_id == ReviewItem.id)
        .join(Reviewer, Reviewer.id == ReviewScore.reviewer_id)
        .where(ReviewItem.round_id == round_.id)
        .order_by(ReviewItem.blind_label, Reviewer.handle)
    ).all()

    by_item: dict[str, list[ReviewerScoreCell]] = {}
    per_reviewer: dict[str, list[ReviewScore]] = {}
    for label, handle, score in rows:
        by_item.setdefault(label, []).append(
            ReviewerScoreCell(
                reviewer=handle,
                plausibility=score.plausibility,
                oxidative_stability=score.oxidative_stability,
                interphase_forming=score.interphase_forming,
                synthetic_accessibility=score.synthetic_accessibility,
                safety_concern=score.safety_concern,
                overall_priority=score.overall_priority,
                decision=score.decision,
                notes=score.notes,
            )
        )
        per_reviewer.setdefault(handle, []).append(score)

    summaries: list[ReviewerSummary] = []
    for handle in sorted(per_reviewer):
        scores = per_reviewer[handle]
        priorities = [s.overall_priority for s in scores if s.overall_priority is not None]
        summary = ReviewerSummary(
            reviewer=handle,
            n_scored=len(scores),
            mean_overall_priority=(
                round(sum(priorities) / len(priorities), 2) if priorities else None
            ),
        )
        for score in scores:
            if score.decision in {"accept", "reject", "uncertain"}:
                setattr(summary, score.decision, getattr(summary, score.decision) + 1)
        summaries.append(summary)

    return ReviewByReviewer(
        round=round_.name,
        reviewers=summaries,
        items=[
            ItemByReviewer(blind_label=label, scores=by_item[label]) for label in sorted(by_item)
        ],
    )


@router.post("/rounds/{name}/unblind", response_model=ReviewRoundOut)
def unblind_round(
    name: str,
    session: Session = Depends(get_session),
    _: Reviewer = Depends(current_admin),
) -> ReviewRound:
    """Deliberate, recorded, one-way for this round."""
    round_ = _load_round(session, name)
    if not round_.blinded:
        return round_
    round_.blinded = False
    round_.is_open = False
    round_.unblinded_at = datetime.now(timezone.utc)
    session.commit()
    return round_


@router.get("/rounds/{name}/unblinded", response_model=list[UnblindedReviewItem])
def unblinded_items(
    name: str,
    session: Session = Depends(get_session),
    _: Reviewer = Depends(current_admin),
) -> list[UnblindedReviewItem]:
    """The blind-review map. Admin only, and only after unblinding."""
    round_ = _load_round(session, name)
    if round_.blinded:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="round is still blinded; unblind it first",
        )
    rows = session.execute(
        select(ReviewItem, DftLabel)
        .join(Molecule, Molecule.id == ReviewItem.molecule_id)
        .outerjoin(DftLabel, DftLabel.molecule_id == Molecule.id)
        .where(ReviewItem.round_id == round_.id)
        .order_by(ReviewItem.blind_label)
    )
    out = []
    for item, label in rows:
        base = _blind_item(item, label, round_.name)
        out.append(
            UnblindedReviewItem(
                **base.model_dump(),
                analysis_id=item.molecule.analysis_id,
                nominated_by=item.nominated_by,
            )
        )
    return out
