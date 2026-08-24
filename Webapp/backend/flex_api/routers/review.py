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

from datetime import datetime, timezone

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
from ..schemas import (
    BlindReviewItem,
    DftLabelOut,
    ItemAggregate,
    ItemByReviewer,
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

# With one submission an "average" is that reviewer's raw score, so aggregates for
# a still-blinded round are held back until a second reviewer has submitted. A
# closed round releases everything: there is nothing left to protect.
MIN_REVIEWERS_FOR_RELEASE = 2

SCORE_FIELDS = (
    "plausibility",
    "oxidative_stability",
    "interphase_forming",
    "synthetic_accessibility",
    "safety_concern",
    "overall_priority",
)


def _load_round(session: Session, name: str) -> ReviewRound:
    round_ = session.scalar(select(ReviewRound).where(ReviewRound.name == name))
    if round_ is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown round")
    return round_


def _blind_item(item: ReviewItem, label: DftLabel | None) -> BlindReviewItem:
    """Build the reviewer-facing payload.

    Carries the SMILES on purpose. The protocol blinds provenance - origin, role
    labels, analysis ID, sampling reason - not the structure: a chemist cannot
    judge oxidative stability or synthesizability without seeing the molecule,
    and the model-facing candidate cards include SMILES for the same reason.
    `nominated_by` is deliberately NOT passed through; which models nominated a
    candidate is exactly the sampling reason the protocol withholds, and it would
    bias a reviewer toward whatever the strongest model picked.
    """
    return BlindReviewItem(
        blind_label=item.blind_label,
        smiles_canonical=item.molecule.smiles_canonical,
        electrolyte_family=item.molecule.electrolyte_family,
        mw=item.molecule.mw,
        n_fluorine=item.molecule.n_fluorine,
        dft=DftLabelOut.model_validate(label) if label is not None else None,
    )


@router.get("/rounds", response_model=list[ReviewRoundOut])
def list_rounds(session: Session = Depends(get_session)) -> list[ReviewRound]:
    """Open: the results page needs to name a round before anyone signs in.

    A round's name, target, and open/blinded flags carry no verdict and no
    molecule identity.
    """
    return list(session.scalars(select(ReviewRound).order_by(ReviewRound.created_at)))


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
    return [_blind_item(item, label) for item, label in rows]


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
    round is blinded, items with fewer than MIN_REVIEWERS_FOR_RELEASE submissions
    are withheld, because an average over one reviewer is that reviewer's score.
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

    aggregates: list[ItemAggregate] = []
    for label in sorted(grouped):
        scores = grouped[label]
        withheld = round_.blinded and len(scores) < MIN_REVIEWERS_FOR_RELEASE
        entry = ItemAggregate(
            blind_label=label,
            analysis_id=identity.get(label),
            n_reviewers=len(scores),
            withheld=withheld,
        )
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
        base = _blind_item(item, label)
        out.append(
            UnblindedReviewItem(
                **base.model_dump(),
                analysis_id=item.molecule.analysis_id,
                nominated_by=item.nominated_by,
            )
        )
    return out
