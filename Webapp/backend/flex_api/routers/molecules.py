"""Molecule and molecular-space reads.

These serve pipeline data that already exists in the repository, so they need a
login but no special role.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import DftLabel, Molecule, Projection, SpaceVersion
from ..schemas import (
    DftLabelOut,
    MoleculeDetail,
    MoleculeSummary,
    ProjectionPoint,
    SpaceVersionOut,
)
from ..security import current_reviewer

router = APIRouter(prefix="/api", tags=["molecules"], dependencies=[Depends(current_reviewer)])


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
        select(Molecule.analysis_id, Projection.x, Projection.y, Projection.cluster_label)
        .join(Projection, Projection.molecule_id == Molecule.id)
        .where(Projection.space_version_id == version.id)
    )
    if cluster is not None:
        stmt = stmt.where(Projection.cluster_label == cluster)
    stmt = stmt.order_by(Molecule.id).limit(limit).offset(offset)
    return [
        ProjectionPoint(analysis_id=a, x=x, y=y, cluster_label=c)
        for a, x, y, c in session.execute(stmt)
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
