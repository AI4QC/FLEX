"""
DOI discovery script (doi_discovery.py).

Goal:
- Automatically discover as many fluorinated electrolyte papers as possible;
- Use Crossref's public REST API with carefully chosen keyword queries;
- Filter to journal articles from year 2000 onwards;
- Prefer energy/materials-related high-impact journals (EES, Joule, AEM, AFM, AM, CEJ, etc.);
- Keep only papers from Elsevier / Wiley / Springer, so that TDM can be applied later.

Output:
- Append de-duplicated DOIs to data/doi_list_seed.csv with columns:
  doi,publisher,priority,year,journal,source_query

Usage (typical):
    python doi_discovery.py

Then:
    python pipeline_full.py
"""

import csv
import logging
import os
import time
from typing import Any, Dict, List, Optional, Set

import requests

from config import USER_AGENT


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("doi_discovery")


CROSSREF_API_URL = "https://api.crossref.org/works"

# Focus on journal articles from 2000 onwards.
YEAR_FROM = 2000

# Maximum number of items to pull per keyword query (to avoid huge result sets).
MAX_ITEMS_PER_QUERY = 500

# Number of rows per Crossref page (do not set too high).
ROWS_PER_PAGE = 100

# Delay between requests to avoid rate limiting.
REQUEST_INTERVAL = 1.0


# Keyword queries targeting fluorinated electrolyte molecules and systems.
KEYWORD_QUERIES: List[str] = [
    # general phrases
    "fluorinated electrolyte",
    "\"fluorinated electrolyte\"",
    "\"fluorine-containing electrolyte\"",
    "\"F-containing electrolyte\"",
    # fluorinated carbonates / typical fluorinated solvents
    "\"fluoroethylene carbonate\"",
    "\"FEC\" electrolyte",
    "\"fluorinated carbonate\" electrolyte",
    "\"fluorinated carbonate solvent\"",
    # fluorinated ethers / HFE-type
    "\"fluorinated ether\" electrolyte",
    "\"hydrofluoroether\" electrolyte",
    "\"HFE\" electrolyte",
    "BTFE electrolyte",
    "TTE electrolyte",
    "TFFE electrolyte",
    # fluorinated additives / salts
    "\"fluorinated additive\" electrolyte",
    "\"LiFSI\" electrolyte",
    "\"LiTFSI\" electrolyte",
    "\"LiPF6\" electrolyte",
    "\"FEC-based electrolyte\"",
    "\"fluorinated solvent\" lithium",
    # fluorinated systems in SEI/high-voltage contexts
    "\"fluorinated\" \"solid electrolyte interphase\"",
    "\"fluorinated\" \"high-voltage electrolyte\"",
]


# High-priority journals (energy, materials, electrochemistry, etc.)
HIGH_PRIORITY_JOURNALS: List[str] = [
    "Energy Storage Materials",
    "Advanced Energy Materials",
    "Joule",
    "Nature Energy",
    "Nature Communications",
    "Nature",
    "Energy & Environmental Science",
    "Energy and Environmental Science",
    "Chem",
    "Advanced Functional Materials",
    "Advanced Materials",
    "Angewandte Chemie International Edition",
    "Angewandte Chemie",
    "Journal of The Electrochemical Society",
    "Journal of the Electrochemical Society",
    "Chemical Engineering Journal",
    "Electrochimica Acta",
    "Journal of Power Sources",
]


def is_high_priority_journal(journal: str) -> bool:
    j_lower = journal.lower()
    for name in HIGH_PRIORITY_JOURNALS:
        if name.lower() in j_lower:
            return True
    return False


def normalize_publisher_name(crossref_publisher: str) -> Optional[str]:
    """
    Map raw publisher names from Crossref into Elsevier / Wiley / Springer / None.
    """
    lower = crossref_publisher.lower()
    if "elsevier" in lower:
        return "Elsevier"
    if "wiley" in lower:
        return "Wiley"
    if "springer" in lower:
        return "Springer"
    if "springer nature" in lower:
        return "Springer"
    return None


def get_year_from_item(item: Dict[str, Any]) -> Optional[int]:
    """
    Extract a reasonable publication year from a Crossref item.
    """

    def extract_year(block: Optional[Dict[str, Any]]) -> Optional[int]:
        if not block:
            return None
        date_parts = block.get("date-parts")
        if not date_parts:
            return None
        try:
            year = int(date_parts[0][0])
            return year
        except Exception:
            return None

    year = extract_year(item.get("published-print"))
    if year is None:
        year = extract_year(item.get("published-online"))
    if year is None:
        year = extract_year(item.get("created"))
    return year


def crossref_fetch_for_query(
    query: str,
    max_items: int = MAX_ITEMS_PER_QUERY,
    rows: int = ROWS_PER_PAGE,
) -> List[Dict[str, Any]]:
    """
    Fetch a limited number of Crossref records for a single keyword query.

    I use cursor-based pagination, filter by year and type, and stop once
    max_items has been reached or there are no more results.
    """
    items: List[Dict[str, Any]] = []
    cursor = "*"

    while True:
        params = {
            "query": query,
            "filter": f"from-pub-date:{YEAR_FROM}-01-01,type:journal-article",
            "rows": rows,
            "cursor": cursor,
        }
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        resp = requests.get(CROSSREF_API_URL, params=params, headers=headers, timeout=30)
        if resp.status_code != 200:
            logger.warning(
                "Crossref query failed (%s): %s %s",
                query,
                resp.status_code,
                resp.text[:200],
            )
            break

        data = resp.json().get("message", {})
        batch = data.get("items", [])
        if not batch:
            break

        for item in batch:
            year = get_year_from_item(item)
            if year is None or year < YEAR_FROM:
                continue
            items.append(item)
            if len(items) >= max_items:
                break

        logger.info(
            "Crossref query '%s': fetched %d/%d items",
            query,
            len(items),
            max_items,
        )

        if len(items) >= max_items:
            break

        next_cursor = data.get("next-cursor")
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor

        time.sleep(REQUEST_INTERVAL)

    return items


def discover_dois() -> List[Dict[str, Any]]:
    """
    Run all keyword queries and collect filtered DOI records.
    """
    all_records: Dict[str, Dict[str, Any]] = {}

    for query in KEYWORD_QUERIES:
        logger.info("Running Crossref query: %s", query)
        items = crossref_fetch_for_query(query)
        for item in items:
            doi = item.get("DOI")
            if not doi:
                continue
            doi = doi.lower().strip()
            publisher_raw = item.get("publisher") or ""
            publisher = normalize_publisher_name(publisher_raw)
            if not publisher:
                # Only keep the three main publishers used in the downstream TDM pipeline.
                continue

            year = get_year_from_item(item)
            journal = ""
            container_titles = item.get("container-title") or []
            if container_titles:
                journal = container_titles[0]

            # Priority:
            # - high: high-impact journals or recent year (>= 2015)
            # - medium: others
            priority = "medium"
            if is_high_priority_journal(journal) or (year and year >= 2015):
                priority = "high"

            rec = all_records.get(doi)
            if rec is None:
                all_records[doi] = {
                    "doi": doi,
                    "publisher": publisher,
                    "priority": priority,
                    "year": year,
                    "journal": journal,
                    "source_query": query,
                }
            else:
                # If the DOI is hit by multiple queries, upgrade its priority if needed.
                if rec["priority"] == "medium" and priority == "high":
                    rec["priority"] = "high"

    logger.info("Total discovered DOIs (three big publishers): %d", len(all_records))
    return list(all_records.values())


def load_existing_dois(csv_path: str) -> Set[str]:
    """
    Load existing DOIs from a seed CSV file to avoid duplicates.
    """
    if not os.path.exists(csv_path):
        return set()
    existing: Set[str] = set()
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            doi = (row.get("doi") or "").lower().strip()
            if doi:
                existing.add(doi)
    return existing


def append_to_csv(records: List[Dict[str, Any]], csv_path: str) -> None:
    """
    Append new DOI records to the seed CSV file.
    """
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)

    file_exists = os.path.exists(csv_path)
    existing_dois = load_existing_dois(csv_path)

    with open(csv_path, "a", encoding="utf-8", newline="") as f:
        fieldnames = ["doi", "publisher", "priority", "year", "journal", "source_query"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()

        added = 0
        for rec in records:
            doi = rec["doi"]
            if doi in existing_dois:
                continue
            writer.writerow(rec)
            existing_dois.add(doi)
            added += 1

    logger.info("Appended %d new DOIs to %s", added, csv_path)


def main():
    """
    Script entry point for DOI discovery.
    """
    out_csv = os.environ.get("DOI_CSV_PATH", "data/doi_list_seed.csv")
    records = discover_dois()

    # Append new records into the CSV for the main pipeline to use.
    append_to_csv(records, out_csv)


if __name__ == "__main__":
    main()

