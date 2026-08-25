"""
Load FLEX pipeline data into the application database.

Reads the committed projection table and writes molecules, the space version, and
per-molecule projected positions. Idempotent: running it twice leaves the same
rows, so it is safe to re-run after a schema change.

Records the source path and its SHA256 on the space version, so a row in the
database can always be traced back to the file it came from - the same rule
docs/data_provenance.md applies to the pipeline.

Usage (from repository root):

    python Webapp/backend/scripts/ingest.py
    python Webapp/backend/scripts/ingest.py --create-admin admin
"""

from __future__ import annotations

import argparse
import csv
import getpass
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from Webapp.backend.flex_api.db import Base, SessionLocal, engine  # noqa: E402
from Webapp.backend.flex_api.models import (  # noqa: E402
    Molecule,
    Projection,
    Reviewer,
    SpaceVersion,
)
from Webapp.backend.flex_api.security import hash_password  # noqa: E402

DEFAULT_LITERATURE = (
    ROOT
    / "Literature_Mining"
    / "molecule_extraction"
    / "results"
    / "clean_data_result"
    / "fluorinated_electrolytes_clean.csv"
)
DEFAULT_PROJECTION = (
    ROOT
    / "Molecular_Space_Definition"
    / "outputs"
    / "space_analysis"
    / "stage_10_expanded_24327"
    / "data"
    / "st"
    / "smiles_transformer_projection.csv"
)
SEED_MOLECULE_CUTOFF = 822


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _num(raw: str | None, cast=float):
    if raw is None or raw.strip() == "":
        return None
    try:
        return cast(float(raw))
    except (TypeError, ValueError):
        return None


def origin_of(analysis_id: str) -> str:
    """mol_0001..mol_0822 are the literature seed library; the rest are generated."""
    try:
        index = int(analysis_id.split("_")[-1])
    except (IndexError, ValueError):
        return "unknown"
    return "seed" if index <= SEED_MOLECULE_CUTOFF else "generated"


def ingest_projection(session: Session, path: Path, space_name: str, method: str) -> dict[str, int]:
    with path.open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise RuntimeError(f"{path} has no rows")

    cluster_labels = {int(float(r["cluster_label"])) for r in rows if r.get("cluster_label")}
    version = session.scalar(
        select(SpaceVersion).where(SpaceVersion.name == space_name, SpaceVersion.method == method)
    )
    if version is None:
        version = SpaceVersion(name=space_name, method=method)
        session.add(version)
    version.n_molecules = len(rows)
    version.n_clusters = len([c for c in cluster_labels if c != -1])
    version.source_path = str(path.relative_to(ROOT))
    version.source_sha256 = sha256_of(path)
    session.flush()

    existing = {m.analysis_id: m for m in session.scalars(select(Molecule))}
    known_projections = {
        p.molecule_id
        for p in session.scalars(
            select(Projection).where(Projection.space_version_id == version.id)
        )
    }

    created_molecules = 0
    created_projections = 0
    for row in rows:
        analysis_id = row["analysis_id"].strip()
        molecule = existing.get(analysis_id)
        if molecule is None:
            molecule = Molecule(analysis_id=analysis_id, origin=origin_of(analysis_id))
            session.add(molecule)
            existing[analysis_id] = molecule
            created_molecules += 1
        molecule.smiles_canonical = row.get("smiles_canonical") or ""
        molecule.name = row.get("name") or None
        molecule.formula = row.get("formula") or None
        molecule.electrolyte_family = row.get("electrolyte_family") or None
        molecule.mw = _num(row.get("mw"))
        molecule.n_atoms = _num(row.get("n_atoms"), int)
        molecule.n_heavy_atoms = _num(row.get("n_heavy_atoms"), int)
        molecule.n_fluorine = _num(row.get("n_fluorine"), int)
        molecule.n_oxygen = _num(row.get("n_oxygen"), int)
        molecule.n_nitrogen = _num(row.get("n_nitrogen"), int)
        molecule.n_sulfur = _num(row.get("n_sulfur"), int)
        molecule.formal_charge = _num(row.get("formal_charge"), int)
        molecule.smiles_raw = row.get("smiles_raw") or None
        molecule.verified_by = row.get("verified_by") or None
        molecule.roles = row.get("roles") or None
        molecule.doi_count = _num(row.get("doi_count"), int)
        session.flush()

        if molecule.id not in known_projections:
            session.add(
                Projection(
                    space_version_id=version.id,
                    molecule_id=molecule.id,
                    x=float(row["x"]),
                    y=float(row["y"]),
                    cluster_label=int(float(row["cluster_label"])),
                    cluster_confidence=_num(row.get("cluster_confidence")),
                    cluster_assignment_stage=row.get("cluster_assignment_stage") or None,
                    local_density_score=_num(row.get("local_density_score")),
                )
            )
            known_projections.add(molecule.id)
            created_projections += 1

    session.commit()
    return {
        "rows_read": len(rows),
        "molecules_created": created_molecules,
        "projections_created": created_projections,
        "clusters": version.n_clusters or 0,
    }


def ingest_literature(session: Session, path: Path) -> dict[str, int]:
    """Attach the DOIs each seed molecule was extracted from.

    Joins on raw SMILES, not name: the literature table has 822 rows but only 713
    distinct names, so a name join would mismatch 109 of them. Raw SMILES is
    unique across all 822.
    """
    with path.open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    by_smiles = {r["smiles"].strip(): r for r in rows if r.get("smiles")}
    if len(by_smiles) != len(rows):
        raise RuntimeError(
            f"{path} has {len(rows)} rows but only {len(by_smiles)} distinct SMILES; "
            "the join key is not unique"
        )

    matched = 0
    for molecule in session.scalars(select(Molecule).where(Molecule.origin == "seed")):
        record = by_smiles.get((molecule.smiles_raw or "").strip())
        if record is None:
            continue
        molecule.dois = record.get("dois") or None
        molecule.roles = record.get("roles") or molecule.roles
        matched += 1
    session.commit()
    return {"literature_rows": len(rows), "seed_molecules_matched": matched}


def create_admin(session: Session, handle: str) -> None:
    if session.scalar(select(Reviewer).where(Reviewer.handle == handle)) is not None:
        print(f"  account {handle!r} already exists; leaving it alone")
        return
    password = getpass.getpass(f"password for {handle}: ")
    confirm = getpass.getpass("confirm: ")
    if password != confirm:
        raise SystemExit("passwords did not match")
    session.add(
        Reviewer(handle=handle, display_name=handle, password_hash=hash_password(password), role="admin")
    )
    session.commit()
    print(f"  created admin {handle!r}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projection", type=Path, default=DEFAULT_PROJECTION)
    parser.add_argument("--literature", type=Path, default=DEFAULT_LITERATURE)
    parser.add_argument("--space-name", default="stage_10_expanded_24327")
    parser.add_argument("--method", default="smiles_transformer")
    parser.add_argument("--create-admin", metavar="HANDLE", default=None)
    parser.add_argument("--skip-projection", action="store_true")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        if not args.skip_projection:
            stats = ingest_projection(session, args.projection, args.space_name, args.method)
            print(f"ingested {args.projection.relative_to(ROOT)}")
            for key, value in stats.items():
                print(f"  {key}: {value}")
            stats = ingest_literature(session, args.literature)
            print(f"attached literature provenance from {args.literature.relative_to(ROOT)}")
            for key, value in stats.items():
                print(f"  {key}: {value}")
        if args.create_admin:
            create_admin(session, args.create_admin)
    finally:
        session.close()


if __name__ == "__main__":
    main()
