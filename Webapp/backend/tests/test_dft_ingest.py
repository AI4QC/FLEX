from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from Webapp.backend.flex_api.dft_ingest import REQUIRED_FIELDS, ingest_dft
from Webapp.backend.flex_api.models import DftLabel, Molecule


def _write_dft(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REQUIRED_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def _row(analysis_id: str, status: str, *, homo: str = "-7.1") -> dict[str, str]:
    return {
        "analysis_id": analysis_id,
        "dft_status": status,
        "homo_ev": homo,
        "lumo_ev": "-1.2" if homo else "",
        "gap_ev": "5.9" if homo else "",
        "dipole_debye": "3.4" if homo else "",
        "esp_min_kcal_mol": "-20.0" if homo else "",
        "esp_max_kcal_mol": "30.0" if homo else "",
        "esp_variance": "125.0" if homo else "",
        "volume_ang3": "140.0" if homo else "",
        "source_export": "test.csv",
        "source_sha256": "a" * 64,
    }


def _test_path(name: str) -> Path:
    database = os.environ["FLEX_DATABASE_URL"].removeprefix("sqlite:///")
    return Path(database).with_name(name)


def test_ingest_dft_is_complete_and_idempotent(
    session: Session, fixture_data: dict[str, object]
) -> None:
    molecule_ids = sorted(session.scalars(select(Molecule.analysis_id)))
    path = _test_path("dft-complete.csv")
    _write_dft(
        path,
        [
            _row(molecule_ids[0], "complete"),
            _row(molecule_ids[1], "pending", homo=""),
        ],
    )

    first = ingest_dft(session, path)
    second = ingest_dft(session, path)
    labels = list(session.scalars(select(DftLabel).order_by(DftLabel.molecule_id)))

    assert first == {
        "rows_read": 2,
        "labels_created": 2,
        "labels_updated": 0,
        "status_counts": {"complete": 1, "pending": 1},
    }
    assert second["labels_created"] == 0
    assert second["labels_updated"] == 2
    assert len(labels) == 2
    assert labels[0].homo_ev == pytest.approx(-7.1)
    assert labels[1].homo_ev is None


def test_ingest_dft_rejects_incomplete_or_duplicate_identity(
    session: Session, fixture_data: dict[str, object]
) -> None:
    molecule_id = session.scalar(select(Molecule.analysis_id).order_by(Molecule.analysis_id))
    path = _test_path("dft-duplicate.csv")
    _write_dft(path, [_row(molecule_id, "complete"), _row(molecule_id, "complete")])

    with pytest.raises(ValueError, match="duplicate analysis_id"):
        ingest_dft(session, path)
