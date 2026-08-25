"""Validated, idempotent import of the complete FLEX DFT label export."""

from __future__ import annotations

import csv
import math
from collections import Counter
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import DftLabel, Molecule


NUMERIC_FIELDS = (
    "homo_ev",
    "lumo_ev",
    "gap_ev",
    "dipole_debye",
    "esp_min_kcal_mol",
    "esp_max_kcal_mol",
    "esp_variance",
    "volume_ang3",
)
REQUIRED_FIELDS = (
    "analysis_id",
    "dft_status",
    *NUMERIC_FIELDS,
    "source_export",
    "source_sha256",
)


def _number(raw: str) -> float | None:
    if not raw.strip():
        return None
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError(f"non-finite DFT value: {raw!r}")
    return value


def ingest_dft(session: Session, path: Path) -> dict[str, object]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing_fields = sorted(set(REQUIRED_FIELDS) - set(reader.fieldnames or []))
        if missing_fields:
            raise ValueError(f"{path} missing fields: {missing_fields}")
        rows = list(reader)
    if not rows:
        raise ValueError(f"{path} has no rows")

    analysis_ids = [row["analysis_id"].strip() for row in rows]
    duplicate_ids = sorted(key for key, count in Counter(analysis_ids).items() if count > 1)
    if duplicate_ids:
        raise ValueError(f"duplicate analysis_id values: {duplicate_ids[:10]}")

    molecules = {row.analysis_id: row for row in session.scalars(select(Molecule))}
    expected_ids = set(molecules)
    observed_ids = set(analysis_ids)
    missing_ids = sorted(expected_ids - observed_ids)
    unexpected_ids = sorted(observed_ids - expected_ids)
    if missing_ids or unexpected_ids:
        raise ValueError(
            "DFT identity coverage mismatch: "
            f"missing={missing_ids[:10]} unexpected={unexpected_ids[:10]}"
        )

    existing = {
        label.molecule_id: label
        for label in session.scalars(select(DftLabel))
    }
    created = updated = 0
    statuses: Counter[str] = Counter()
    for row in rows:
        molecule = molecules[row["analysis_id"].strip()]
        label = existing.get(molecule.id)
        if label is None:
            label = DftLabel(molecule_id=molecule.id)
            session.add(label)
            existing[molecule.id] = label
            created += 1
        else:
            updated += 1

        status = row["dft_status"].strip() or None
        label.dft_status = status
        statuses[status or "missing"] += 1
        for field in NUMERIC_FIELDS:
            setattr(label, field, _number(row[field]))
        label.source_export = row["source_export"].strip() or None
        source_sha256 = row["source_sha256"].strip().lower()
        if len(source_sha256) != 64 or any(char not in "0123456789abcdef" for char in source_sha256):
            raise ValueError(f"invalid source_sha256 for {molecule.analysis_id}")
        label.source_sha256 = source_sha256

    session.commit()
    return {
        "rows_read": len(rows),
        "labels_created": created,
        "labels_updated": updated,
        "status_counts": dict(sorted(statuses.items())),
    }
