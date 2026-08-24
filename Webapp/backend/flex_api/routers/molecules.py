"""Molecule and molecular-space reads.

Open, no login. Reads are public by design: this is the published science, and the
site is meant to be browsable. A login is required only to write, and separately
for review data - see routers/review.py, where public reads would break the blind.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_session
from ..depiction import DepictionError, smiles_to_svg
from ..models import DftLabel, Molecule, Projection, SpaceVersion
from ..schemas import (
    DftLabelOut,
    FamilyCount,
    LiteratureSummary,
    MoleculeDetail,
    MoleculeSummary,
    ProjectionPoint,
    RoleCount,
    SpaceSummary,
    SpaceVersionOut,
)

router = APIRouter(prefix="/api", tags=["molecules"])


@router.get("/spaces", response_model=list[SpaceVersionOut])
def list_spaces(session: Session = Depends(get_session)) -> list[SpaceVersion]:
    return list(session.scalars(select(SpaceVersion).order_by(SpaceVersion.name)))


@router.get("/molecules", response_model=list[MoleculeSummary])
def list_molecules(
    session: Session = Depends(get_session),
    origin: str | None = Query(default=None, pattern="^(seed|generated)$"),
    family: str | None = None,
    min_fluorine: int | None = Query(default=None, ge=0),
    q: str | None = Query(default=None, description="substring match on canonical SMILES"),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> list[Molecule]:
    stmt = select(Molecule)
    if origin:
        stmt = stmt.where(Molecule.origin == origin)
    if family:
        stmt = stmt.where(Molecule.electrolyte_family == family)
    if min_fluorine is not None:
        stmt = stmt.where(Molecule.n_fluorine >= min_fluorine)
    if q:
        stmt = stmt.where(Molecule.smiles_canonical.contains(q))
    stmt = stmt.order_by(Molecule.analysis_id).limit(limit).offset(offset)
    return list(session.scalars(stmt))


@router.get("/molecules/{analysis_id}", response_model=MoleculeDetail)
def get_molecule(analysis_id: str, session: Session = Depends(get_session)) -> Molecule:
    molecule = session.scalar(select(Molecule).where(Molecule.analysis_id == analysis_id))
    if molecule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown molecule")
    return molecule


@router.get("/molecules/{analysis_id}/dft", response_model=DftLabelOut)
def get_molecule_dft(analysis_id: str, session: Session = Depends(get_session)) -> DftLabel:
    label = session.scalar(
        select(DftLabel).join(Molecule).where(Molecule.analysis_id == analysis_id)
    )
    if label is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="no DFT label for this molecule"
        )
    return label


@router.get(
    "/molecules/{analysis_id}/structure.svg",
    response_class=Response,
    responses={200: {"content": {"image/svg+xml": {}}}},
)
def molecule_structure(
    analysis_id: str,
    session: Session = Depends(get_session),
    width: int = Query(default=320, ge=80, le=800),
    height: int = Query(default=240, ge=80, le=800),
) -> Response:
    molecule = session.scalar(select(Molecule).where(Molecule.analysis_id == analysis_id))
    if molecule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown molecule")
    try:
        svg = smiles_to_svg(molecule.smiles_canonical, width, height)
    except DepictionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    # Molecules are immutable, so this can be cached hard.
    return Response(
        content=svg,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=604800, immutable"},
    )


@router.get("/spaces/{name}/points", response_model=list[ProjectionPoint])
def space_points(
    name: str,
    session: Session = Depends(get_session),
    method: str = "smiles_transformer",
    cluster: int | None = Query(default=None, description="-1 selects HDBSCAN noise"),
    limit: int = Query(default=5000, ge=1, le=30000),
    offset: int = Query(default=0, ge=0),
) -> list[ProjectionPoint]:
    version = session.scalar(
        select(SpaceVersion).where(SpaceVersion.name == name, SpaceVersion.method == method)
    )
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown space")
    stmt = (
        select(
            Molecule.analysis_id,
            Projection.x,
            Projection.y,
            Projection.cluster_label,
            Molecule.electrolyte_family,
        )
        .join(Projection, Projection.molecule_id == Molecule.id)
        .where(Projection.space_version_id == version.id)
    )
    if cluster is not None:
        stmt = stmt.where(Projection.cluster_label == cluster)
    stmt = stmt.order_by(Molecule.id).limit(limit).offset(offset)
    return [
        ProjectionPoint(analysis_id=a, x=x, y=y, cluster_label=c, electrolyte_family=f)
        for a, x, y, c, f in session.execute(stmt)
    ]


@router.get("/spaces/{name}/clusters")
def space_clusters(
    name: str, session: Session = Depends(get_session), method: str = "smiles_transformer"
) -> list[dict[str, object]]:
    version = session.scalar(
        select(SpaceVersion).where(SpaceVersion.name == name, SpaceVersion.method == method)
    )
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown space")
    stmt = (
        select(
            Projection.cluster_label,
            func.count(Projection.id),
            func.avg(Molecule.n_fluorine),
            func.avg(Molecule.mw),
        )
        .join(Molecule, Molecule.id == Projection.molecule_id)
        .where(Projection.space_version_id == version.id)
        .group_by(Projection.cluster_label)
        .order_by(Projection.cluster_label)
    )
    return [
        {
            "cluster_label": label,
            "size": size,
            "mean_n_fluorine": round(f, 2) if f is not None else None,
            "mean_mw": round(mw, 1) if mw is not None else None,
            "is_noise": label == -1,
        }
        for label, size, f, mw in session.execute(stmt)
    ]


@router.get("/spaces/{name}/summary", response_model=SpaceSummary)
def space_summary(
    name: str, session: Session = Depends(get_session), method: str = "smiles_transformer"
) -> SpaceSummary:
    version = session.scalar(
        select(SpaceVersion).where(SpaceVersion.name == name, SpaceVersion.method == method)
    )
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown space")
    total = (
        session.scalar(
            select(func.count(Projection.id)).where(Projection.space_version_id == version.id)
        )
        or 0
    )
    n_noise = (
        session.scalar(
            select(func.count(Projection.id)).where(
                Projection.space_version_id == version.id, Projection.cluster_label == -1
            )
        )
        or 0
    )
    by_origin = dict(
        session.execute(
            select(Molecule.origin, func.count(Molecule.id))
            .join(Projection, Projection.molecule_id == Molecule.id)
            .where(Projection.space_version_id == version.id)
            .group_by(Molecule.origin)
        ).all()
    )
    return SpaceSummary(
        name=version.name,
        method=version.method,
        n_molecules=version.n_molecules,
        n_clusters=version.n_clusters,
        n_noise=n_noise,
        noise_fraction=round(n_noise / total, 4) if total else 0.0,
        n_seed=int(by_origin.get("seed", 0)),
        n_generated=int(by_origin.get("generated", 0)),
    )


@router.get("/spaces/{name}/families", response_model=list[FamilyCount])
def space_families(
    name: str, session: Session = Depends(get_session), method: str = "smiles_transformer"
) -> list[FamilyCount]:
    version = session.scalar(
        select(SpaceVersion).where(SpaceVersion.name == name, SpaceVersion.method == method)
    )
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown space")
    rows = session.execute(
        select(Molecule.electrolyte_family, func.count(Molecule.id))
        .join(Projection, Projection.molecule_id == Molecule.id)
        .where(Projection.space_version_id == version.id)
        .group_by(Molecule.electrolyte_family)
        .order_by(func.count(Molecule.id).desc())
    )
    return [FamilyCount(electrolyte_family=f, count=c) for f, c in rows]


@router.get("/literature/summary", response_model=LiteratureSummary)
def literature_summary(session: Session = Depends(get_session)) -> LiteratureSummary:
    """Aggregates over the literature-derived seed library.

    Roles and DOIs are semicolon-separated text rather than relations, so the
    counting happens here in Python. At 822 rows that is cheaper than the schema
    a proper many-to-many would need.
    """
    rows = session.execute(
        select(Molecule.roles, Molecule.dois, Molecule.doi_count).where(
            Molecule.origin == "seed"
        )
    ).all()
    role_counts: dict[str, int] = {}
    unique_dois: set[str] = set()
    doi_counts: list[int] = []
    for roles, dois, doi_count in rows:
        for role in (roles or "").split(";"):
            role = role.strip()
            if role:
                role_counts[role] = role_counts.get(role, 0) + 1
        for doi in (dois or "").split(";"):
            doi = doi.strip()
            if doi:
                unique_dois.add(doi)
        if doi_count:
            doi_counts.append(int(doi_count))
    return LiteratureSummary(
        n_molecules=len(rows),
        n_unique_dois=len(unique_dois),
        n_single_paper_molecules=sum(1 for count in doi_counts if count == 1),
        max_doi_count=max(doi_counts) if doi_counts else 0,
        roles=[
            RoleCount(role=role, count=count)
            for role, count in sorted(role_counts.items(), key=lambda kv: -kv[1])
        ],
    )
