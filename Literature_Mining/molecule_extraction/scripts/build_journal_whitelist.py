"""
Build an initial journal whitelist for the molecule-extraction pipeline.

This script reads the OpenAlex venue statistics produced by
`analyze_openalex_electrolytes.py` and writes a draft whitelist:

    data/openalex_venues_journals.csv
        -> data/journal_whitelist.csv

The whitelist can then be manually edited to keep only chemistry/
materials journals that are clearly relevant to Li/Na battery
electrolytes (especially fluorinated electrolytes).

Columns in the output:
    journal_name, count, median_year, selected

By default, the top-N journals by count are marked selected=true.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import List


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
JOURNAL_DIR = DATA_DIR / "journals"


def load_journals(path: Path) -> List[dict]:
    rows: List[dict] = []
    with path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)
    return rows


def main() -> None:
    src = DATA_DIR / "openalex_venues_journals.csv"
    if not src.exists():
        raise FileNotFoundError(f"Source file not found: {src}")

    journals = load_journals(src)
    if not journals:
        raise RuntimeError("No journal records found in openalex_venues_journals.csv")

    # Take the top-N by count as initial candidates.
    # You can change this number if needed.
    top_n = 120
    journals = journals[:top_n]

    JOURNAL_DIR.mkdir(parents=True, exist_ok=True)
    out_path = JOURNAL_DIR / "journal_whitelist.csv"
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["journal_name", "count", "median_year", "selected"])
        for row in journals:
            journal_name = row.get("journal_name", "")
            count = row.get("count", "")
            median_year = row.get("median_year", "")
            # default to selected; user can manually flip to false
            writer.writerow([journal_name, count, median_year, "true"])

    print(f"[INFO] Wrote draft whitelist to {out_path}")
    print("[INFO] Please review and edit 'selected' flags manually before DOI discovery.")


if __name__ == "__main__":
    main()
