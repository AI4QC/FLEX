"""
Analyze DOI distribution for the current DOI seed.

This script reads:
    data/doi_list_seed.csv

and produces simple distribution summaries:
    - per-publisher DOI counts
    - per-journal DOI counts
    - per-year DOI counts
    - coarse task categories (Li vs Na, carbonate vs ether/FEC)

Outputs (written under data/):
    doi_dist_publishers.csv
    doi_dist_journals.csv
    doi_dist_years.csv
    doi_dist_categories.csv
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DOI_DIR = DATA_DIR / "doi"
STATS_DIR = DATA_DIR / "doi_stats"


@dataclass
class DoiRow:
    doi: str
    publisher: str
    journal: str
    year: Optional[int]
    source_query: str


def load_doi_rows(path: Path) -> List[DoiRow]:
    rows: List[DoiRow] = []
    if not path.exists():
        raise FileNotFoundError(f"DOI seed file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            doi = (row.get("doi") or "").strip()
            if not doi:
                continue
            publisher = (row.get("publisher") or "").strip()
            journal = (row.get("journal") or "").strip()
            source_query = (row.get("source_query") or "").strip()

            year_val: Optional[int] = None
            year_str = (row.get("pub_year") or "").strip()
            if year_str:
                try:
                    year_val = int(year_str)
                except ValueError:
                    year_val = None

            rows.append(
                DoiRow(
                    doi=doi,
                    publisher=publisher,
                    journal=journal,
                    year=year_val,
                    source_query=source_query,
                )
            )
    return rows


def summarize_publishers(rows: List[DoiRow], out_path: Path) -> None:
    counter: Counter[str] = Counter(r.publisher or "Unknown" for r in rows)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["publisher", "count"])
        for publisher, count in counter.most_common():
            writer.writerow([publisher, count])


def summarize_journals(rows: List[DoiRow], out_path: Path, top_n: int = 200) -> None:
    counter: Counter[str] = Counter(r.journal or "Unknown" for r in rows)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["journal", "count"])
        for journal, count in counter.most_common(top_n):
            writer.writerow([journal, count])


def summarize_years(rows: List[DoiRow], out_path: Path) -> None:
    counter: Counter[str] = Counter(
        str(r.year) if r.year is not None else "Unknown" for r in rows
    )
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["pub_year", "count"])
        for year, count in sorted(
            counter.items(),
            key=lambda kv: (kv[0] == "Unknown", kv[0]),
        ):
            writer.writerow([year, count])


def categorize_row(r: DoiRow) -> str:
    """
    Coarse task categories based on source_query:
        - Li_carbonate
        - Li_ether
        - Na_carbonate
        - Na_ether
        - mixed_or_other
    """
    q = r.source_query.lower()
    is_li = "lithium" in q or "li " in q
    is_na = "sodium" in q or "na " in q

    is_carbonate = "carbonate" in q
    is_ether = "ether" in q or "fec" in q or "fluoroethylene carbonate" in q

    if is_li and is_carbonate and not is_na:
        return "Li_carbonate"
    if is_li and is_ether and not is_na:
        return "Li_ether"
    if is_na and is_carbonate and not is_li:
        return "Na_carbonate"
    if is_na and is_ether and not is_li:
        return "Na_ether"
    return "mixed_or_other"


def summarize_categories(rows: List[DoiRow], out_path: Path) -> None:
    counter: Counter[str] = Counter(categorize_row(r) for r in rows)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["category", "count"])
        for cat, count in counter.most_common():
            writer.writerow([cat, count])


def main() -> None:
    src = DOI_DIR / "doi_list_seed.csv"
    rows = load_doi_rows(src)
    print(f"[INFO] Loaded {len(rows)} DOI rows from {src}")

    STATS_DIR.mkdir(parents=True, exist_ok=True)

    summarize_publishers(rows, STATS_DIR / "doi_dist_publishers.csv")
    print("[INFO] Wrote publisher distribution.")

    summarize_journals(rows, STATS_DIR / "doi_dist_journals.csv")
    print("[INFO] Wrote journal distribution (top 200).")

    summarize_years(rows, STATS_DIR / "doi_dist_years.csv")
    print("[INFO] Wrote year distribution.")

    summarize_categories(rows, STATS_DIR / "doi_dist_categories.csv")
    print("[INFO] Wrote coarse category distribution (Li/Na, carbonate/ether).")


if __name__ == "__main__":
    main()
