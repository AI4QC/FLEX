from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Iterable, List, Dict, Any

import pandas as pd


logger = logging.getLogger(__name__)


def load_seed_molecules(path: Path) -> List[Dict[str, Any]]:
    """
    Load seed molecules from a JSON Lines file.

    Each line is expected to be a JSON object with at least a
    'smiles' field. Records without SMILES are skipped.
    """
    records: List[Dict[str, Any]] = []
    if not path.exists():
        raise FileNotFoundError(f"Seed JSONL file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            text = line.strip()
            if not text:
                continue
            try:
                obj = json.loads(text)
            except json.JSONDecodeError as exc:
                logger.warning(
                    "Failed to parse JSON on line %d in %s: %s",
                    line_no,
                    path,
                    exc,
                )
                continue

            smiles = obj.get("smiles")
            if not smiles:
                logger.debug(
                    "Skipping record without SMILES on line %d in %s",
                    line_no,
                    path,
                )
                continue
            records.append(obj)

    logger.info("Loaded %d seed molecules from %s", len(records), path)
    return records


def write_jsonl(records: Iterable[Dict[str, Any]], path: Path) -> None:
    """
    Write an iterable of dictionaries to a JSON Lines file.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            json.dump(record, f, ensure_ascii=False)
            f.write("\n")
            count += 1
    logger.info("Wrote %d records to %s", count, path)


def write_csv(df: pd.DataFrame, path: Path) -> None:
    """
    Save a DataFrame as CSV with UTF-8 encoding.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    logger.info("Wrote DataFrame with %d rows to %s", len(df), path)


