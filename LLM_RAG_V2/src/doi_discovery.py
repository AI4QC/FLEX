"""
DOI discovery utilities for LLM_RAG_V2.

This module contains:
    - Crossref-based DOI discovery helpers (called from scripts/doi_discovery_crossref.py)
    - OpenAlex-based DOI discovery helpers (called from scripts/doi_discovery_openalex.py)
    - A small built-in list of DOIs across major publishers that can be
      used for TDM download smoke tests.

Command-line entrypoints are kept in scripts/ and import the functions
defined here, so that all discovery logic lives in the src/ package.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

import requests

from .config import USER_AGENT


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"


# ---------------------------------------------------------------------------
# Crossref-based discovery helpers
# ---------------------------------------------------------------------------

CROSSREF_WORKS_URL = "https://api.crossref.org/works"


GENERAL_ELECTROLYTE_QUERIES: List[str] = [
    "liquid electrolyte",
    "electrolyte solution",
    "carbonate-based electrolyte",
    "ether-based electrolyte",
    "organic electrolyte",
    "non-aqueous electrolyte",
    "electrolyte for lithium metal battery",
    "electrolyte for sodium battery",
]

FLUORO_ELECTROLYTE_QUERIES: List[str] = [
    "lithium battery fluorinated electrolyte",
    "lithium metal fluorinated electrolyte",
    "\"fluorinated carbonate\" electrolyte",
    "\"fluorinated ether\" electrolyte",
    "fluorinated solvent additive electrolyte",
    "fluorinated cosolvent electrolyte",
    "FEC electrolyte",
    "fluoroethylene carbonate electrolyte",
    "FEMC electrolyte",
    "HFE electrolyte",
    "BTFE electrolyte",
    "sodium battery fluorinated electrolyte",
    "sodium-ion fluorinated electrolyte",
    "sodium-ion battery fluorinated carbonate electrolyte",
    "sodium-ion battery fluorinated ether electrolyte",
    "sodium metal fluorinated electrolyte",
]

SOLID_KEYWORDS = [
    "solid-state electrolyte",
    "solid state electrolyte",
    "solid electrolyte",
    "solid-state battery",
    "solid state battery",
    "all-solid-state",
    "all solid-state",
    "polymer electrolyte",
    "polymeric electrolyte",
    "gel polymer electrolyte",
    "solid polymer electrolyte",
    "ceramic electrolyte",
    "sulfide electrolyte",
    "oxide electrolyte",
    "inorganic solid electrolyte",
    "nasicon",
    "llzo",
    "garnet electrolyte",
]


@dataclass
class CrossrefDoiRecord:
    doi: str
    publisher: str
    journal: str
    year: Optional[int]
    source_journal: str
    source_query: str
    priority: int


def _load_whitelist_journals(path: Path) -> List[str]:
    """
    Load journal names from an OOIR-based whitelist CSV.

    Expected columns: journal_name, field, publisher, selected
    """
    journals: List[str] = []
    with path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("selected", "").strip().lower() == "true":
                name = (row.get("journal_name") or "").strip()
                if name:
                    journals.append(name)
    return journals


def _is_solid_or_polymer(item: Dict, journal: str) -> bool:
    """
    Heuristically decide whether a Crossref item is about solid/polymer
    or inorganic electrolytes, based on title, journal and subject.
    """
    parts: List[str] = []

    titles = item.get("title") or []
    parts.extend(str(t) for t in titles)

    containers = item.get("container-title") or []
    parts.extend(str(c) for c in containers)

    subjects = item.get("subject") or []
    parts.extend(str(s) for s in subjects)

    if journal:
        parts.append(journal)

    text = " ".join(parts).lower()
    return any(kw in text for kw in SOLID_KEYWORDS)


def _query_crossref(journal: str, query: str, rows: int = 50) -> Iterable[Dict]:
    """
    Query Crossref for one (journal, query) pair and yield work items.
    """
    params = {
        "query": query,
        "rows": str(rows),
        "filter": f"from-pub-date:2000-01-01,container-title:{journal}",
    }
    resp = requests.get(
        CROSSREF_WORKS_URL, params=params, timeout=30, headers={"User-Agent": USER_AGENT}
    )
    resp.raise_for_status()
    data = resp.json()
    items = data.get("message", {}).get("items") or []
    for it in items:
        yield it


def _extract_crossref_record(
    item: Dict, journal: str, query: str
) -> Optional[CrossrefDoiRecord]:
    """
    Normalize a Crossref item and apply solid/polymer filtering.
    """
    if _is_solid_or_polymer(item, journal):
        return None

    doi = item.get("DOI")
    if not doi:
        return None

    container = item.get("container-title") or []
    journal_name = container[0] if container else journal

    publisher = item.get("publisher") or ""
    pub_year = None
    issued = item.get("issued", {})
    date_parts = issued.get("date-parts") or []
    if date_parts and isinstance(date_parts[0], list) and date_parts[0]:
        pub_year = date_parts[0][0]

    priority = 1
    if "fluorinated" in query.lower():
        priority += 1
    if pub_year and pub_year >= 2015:
        priority += 1

    return CrossrefDoiRecord(
        doi=doi,
        publisher=publisher,
        journal=journal_name,
        year=pub_year,
        source_journal=journal,
        source_query=query,
        priority=priority,
    )


def discover_dois_crossref_from_whitelist(
    whitelist_csv: Path,
) -> List[CrossrefDoiRecord]:
    """
    Discover DOIs from journals listed in a whitelist CSV using Crossref.
    """
    if not whitelist_csv.exists():
        raise FileNotFoundError(
            f"Journal whitelist not found: {whitelist_csv}. "
            "Please build/review it before DOI discovery."
        )

    journals = _load_whitelist_journals(whitelist_csv)
    if not journals:
        raise RuntimeError("No journals marked as selected in whitelist.")

    print(f"[INFO] Loaded {len(journals)} journals from whitelist.")

    seen: Set[str] = set()
    records: List[CrossrefDoiRecord] = []

    for journal in journals:
        print(f"[INFO] Searching Crossref for journal: {journal}")
        for query in GENERAL_ELECTROLYTE_QUERIES + FLUORO_ELECTROLYTE_QUERIES:
            print(f"  [INFO] query='{query}'")
            try:
                items = list(_query_crossref(journal, query, rows=50))
            except Exception as exc:
                print(f"  [WARN] Crossref query failed: {exc}")
                continue

            for item in items:
                rec = _extract_crossref_record(item, journal, query)
                if rec is None:
                    continue
                doi_key = rec.doi.lower().strip()
                if doi_key in seen:
                    continue
                seen.add(doi_key)
                records.append(rec)

            # polite delay
            import time as _time

            _time.sleep(1.0)

    print(f"[INFO] Discovered {len(records)} unique DOIs via Crossref.")
    return records


def save_crossref_records(records: List[CrossrefDoiRecord], path: Path) -> None:
    """
    Save Crossref-based DOI records to CSV in the canonical format.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "doi",
                "publisher",
                "journal",
                "pub_year",
                "source_journal",
                "source_query",
                "priority",
            ]
        )
        for r in records:
            writer.writerow(
                [
                    r.doi,
                    r.publisher,
                    r.journal,
                    r.year if r.year is not None else "",
                    r.source_journal,
                    r.source_query,
                    r.priority,
                ]
            )


def main_crossref() -> None:
    """
    CLI entry for Crossref-based discovery.
    """
    whitelist_path = DATA_DIR / "journal_whitelist_ooir_v1_4_filtered.csv"
    records = discover_dois_crossref_from_whitelist(whitelist_path)
    out_path = DATA_DIR / "doi_list_seed_v1_4.csv"
    save_crossref_records(records, out_path)
    print(f"[INFO] Saved Crossref DOI seed list to {out_path}")


# ---------------------------------------------------------------------------
# OpenAlex-based discovery helpers
# ---------------------------------------------------------------------------

OPENALEX_WORKS_URL = "https://api.openalex.org/works"


OPENALEX_GENERAL_ELECTROLYTE_QUERIES: List[str] = [
    "liquid electrolyte",
    "electrolyte solution",
    "carbonate-based electrolyte",
    "ether-based electrolyte",
    "organic electrolyte",
    "non-aqueous electrolyte",
    "electrolyte for lithium battery",
    "electrolyte for lithium metal battery",
    "electrolyte for sodium battery",
]

OPENALEX_FLUORO_ELECTROLYTE_QUERIES: List[str] = [
    "lithium battery fluorinated electrolyte",
    "lithium metal fluorinated electrolyte",
    "\"fluorinated carbonate\" electrolyte",
    "\"fluorinated ether\" electrolyte",
    "fluorinated solvent additive electrolyte",
    "fluorinated cosolvent electrolyte",
    "FEC electrolyte",
    "fluoroethylene carbonate electrolyte",
    "FEMC electrolyte",
    "HFE electrolyte",
    "BTFE electrolyte",
    "sodium battery fluorinated electrolyte",
    "sodium-ion fluorinated electrolyte",
    "sodium-ion battery fluorinated carbonate electrolyte",
    "sodium-ion battery fluorinated ether electrolyte",
    "sodium metal fluorinated electrolyte",
]

OPENALEX_SOLID_KEYWORDS = SOLID_KEYWORDS

OPENALEX_LIQUID_KEYWORDS = [
    "liquid electrolyte",
    "electrolyte solution",
    "organic electrolyte",
    "carbonate-based electrolyte",
    "ether-based electrolyte",
    "carbonate electrolyte",
    "ether electrolyte",
    "carbonate solvent",
    "ether solvent",
    "non-aqueous electrolyte",
    "liquid organic electrolyte",
]

ELECTROCATALYSIS_KEYWORDS = [
    "electrocatalysis",
    "electrocatalyst",
    "oxygen evolution reaction",
    "hydrogen evolution reaction",
    "oxygen reduction reaction",
    "orr",
    "oer",
    "her",
    "co2 reduction reaction",
    "co2rr",
]


@dataclass
class OpenAlexWorkRecord:
    doi: str
    journal: str
    publisher: Optional[str]
    year: Optional[int]
    work_type: Optional[str]
    source_query: str
    category: str  # liquid / solid_or_polymer / electrocatalysis / unknown


def _load_whitelist_for_openalex(path: Path) -> List[Dict[str, str]]:
    """
    Load journal whitelist and return a list of dicts with journal_name and issn.
    Only selected=true entries are returned.
    """
    rows: List[Dict[str, str]] = []
    if not path.exists():
        raise FileNotFoundError(f"Whitelist file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("selected", "").strip().lower() != "true":
                continue
            name = (row.get("journal_name") or "").strip()
            issn = (row.get("issn") or "").strip()
            if not name or not issn:
                continue
            rows.append({"journal_name": name, "issn": issn})
    return rows


def _build_openalex_filter(issn: str) -> str:
    """
    Build an OpenAlex filter string for one journal ISSN.
    """
    components = [
        "has_abstract:true",
        "from_publication_date:2000-01-01",
        f"primary_location.source.issn:{issn}",
    ]
    return ",".join(components)


def _reconstruct_abstract(inverted_index: Optional[Dict]) -> str:
    if not inverted_index:
        return ""
    word_index = []
    for k, v in inverted_index.items():
        for index in v:
            word_index.append((k, index))
    word_index.sort(key=lambda x: x[1])
    return " ".join([w for w, _ in word_index])


def _classify_openalex_work(work: Dict, source_query: str) -> str:
    parts: List[str] = []
    title = (work.get("title") or "") or ""
    parts.append(title)

    abstract = _reconstruct_abstract(work.get("abstract_inverted_index"))
    parts.append(abstract)

    concepts = work.get("concepts") or []
    for c in concepts:
        parts.append(str(c.get("display_name") or ""))

    parts.append(source_query)

    text = " ".join(parts).lower()

    if any(kw in text for kw in OPENALEX_SOLID_KEYWORDS):
        return "solid_or_polymer"
    if any(kw in text for kw in ELECTROCATALYSIS_KEYWORDS):
        return "electrocatalysis"
    if any(kw in text for kw in OPENALEX_LIQUID_KEYWORDS):
        return "liquid"
    return "unknown"


def _iterate_openalex(
    issn: str, query: str, max_works: int = 300
) -> Iterable[Dict]:
    """
    Iterate over OpenAlex works for a given ISSN and query.
    """
    per_page = 200
    cursor = "*"
    fetched = 0

    params_base = {
        "search": query,
        "filter": _build_openalex_filter(issn),
        "per-page": str(per_page),
    }

    while True:
        params = dict(params_base)
        params["cursor"] = cursor
        resp = requests.get(OPENALEX_WORKS_URL, params=params, timeout=60)
        resp.raise_for_status()
        data = resp.json()
        results = data.get("results") or []
        if not results:
            break

        for w in results:
            yield w
            fetched += 1
            if fetched >= max_works:
                return

        cursor = data.get("meta", {}).get("next_cursor")
        if not cursor:
            break


def discover_dois_openalex_from_whitelist(
    whitelist_csv: Path,
) -> List[OpenAlexWorkRecord]:
    """
    Discover DOIs from journals listed in a whitelist CSV using OpenAlex.
    """
    journals = _load_whitelist_for_openalex(whitelist_csv)
    print(f"[INFO] Loaded {len(journals)} journals from whitelist for OpenAlex search.")

    records: List[OpenAlexWorkRecord] = []
    seen_dois: Set[str] = set()

    queries = OPENALEX_GENERAL_ELECTROLYTE_QUERIES + OPENALEX_FLUORO_ELECTROLYTE_QUERIES

    for j_index, j in enumerate(journals, start=1):
        jname = j["journal_name"]
        issn = j["issn"]
        print(f"[INFO] ({j_index}/{len(journals)}) Journal: {jname} (ISSN={issn})")

        for q in queries:
            print(f"  [INFO] OpenAlex search query='{q}'")
            try:
                for work in _iterate_openalex(issn, q, max_works=300):
                    doi = work.get("doi")
                    if not doi:
                        continue
                    doi_key = doi.lower().strip()
                    if doi_key in seen_dois:
                        continue

                    category = _classify_openalex_work(work, q)
                    if category in ("solid_or_polymer", "electrocatalysis"):
                        continue

                    host_venue = work.get("host_venue") or {}
                    journal_name = host_venue.get("display_name") or jname
                    publisher = host_venue.get("publisher")

                    year = work.get("publication_year")
                    work_type = work.get("type")

                    seen_dois.add(doi_key)
                    records.append(
                        OpenAlexWorkRecord(
                            doi=doi,
                            journal=journal_name,
                            publisher=publisher,
                            year=year,
                            work_type=work_type,
                            source_query=q,
                            category=category,
                        )
                    )
            except Exception as exc:
                print(f"  [WARN] OpenAlex query failed for {jname} / '{q}': {exc}")
                continue

            import time as _time

            _time.sleep(0.5)

    print(f"[INFO] OpenAlex discovery produced {len(records)} unique DOIs.")
    return records


def save_openalex_records(records: List[OpenAlexWorkRecord], path: Path) -> None:
    """
    Save OpenAlex-based DOI records to CSV in the canonical format.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "doi",
                "publisher",
                "journal",
                "pub_year",
                "work_type",
                "source_query",
                "type",
                "source",
            ]
        )
        for r in records:
            writer.writerow(
                [
                    r.doi,
                    r.publisher or "",
                    r.journal,
                    r.year if r.year is not None else "",
                    r.work_type or "",
                    r.source_query,
                    r.category,
                    "openalex",
                ]
            )


def main_openalex() -> None:
    """
    CLI entry for OpenAlex-based discovery.
    """
    whitelist_path = DATA_DIR / "journal_whitelist_ooir_v1_4_filtered.csv"
    records = discover_dois_openalex_from_whitelist(whitelist_path)
    out_path = DATA_DIR / "doi_list_seed_openalex_v1_4.csv"
    save_openalex_records(records, out_path)
    print(f"[INFO] Saved OpenAlex DOI seed list to {out_path}")


# ---------------------------------------------------------------------------
# Built-in TDM test DOIs (small multi-publisher set)
# ---------------------------------------------------------------------------

TDM_TEST_DOIS: List[Dict[str, str]] = [
    # Elsevier (Progress in Energy and Combustion Science)
    {"doi": "10.1016/j.pecs.2019.03.002", "publisher": "Elsevier"},
    {"doi": "10.1016/j.pecs.2020.100846", "publisher": "Elsevier"},
    # Springer (Electrochemical Energy Reviews)
    {"doi": "10.1007/s41918-019-00054-2", "publisher": "Springer"},
    {"doi": "10.1007/s41918-021-00101-x", "publisher": "Springer"},
    # Wiley (Advanced Materials)
    {"doi": "10.1002/adma.202401505", "publisher": "Wiley"},
    {"doi": "10.1002/adma.202403191", "publisher": "Wiley"},
    # ACS (ACS Energy Letters)
    {"doi": "10.1021/acsenergylett.4c01999", "publisher": "American Chemical Society"},
    {"doi": "10.1021/acsenergylett.4c00790", "publisher": "American Chemical Society"},
    # RSC (Natural Product Reports)
    {"doi": "10.1039/a707503k", "publisher": "Royal Society of Chemistry"},
    {"doi": "10.1039/b612600f", "publisher": "Royal Society of Chemistry"},
    # MDPI (Antioxidants)
    {
        "doi": "10.3390/antiox9040336",
        "publisher": "Multidisciplinary Digital Publishing Institute",
    },
    {
        "doi": "10.3390/antiox9070575",
        "publisher": "Multidisciplinary Digital Publishing Institute",
    },
    # Hindawi (Journal of Nanomaterials)
    {"doi": "10.1155/2011/967307", "publisher": "Hindawi"},
    {"doi": "10.1155/2016/4283696", "publisher": "Hindawi"},
    # Springer Nature (book chapters on SpringerLink)
    {"doi": "10.1007/978-981-99-1350-3_4", "publisher": "Springer Nature"},
    {"doi": "10.1007/978-981-19-6282-0_15", "publisher": "Springer Nature"},
    # AAAS (Biomaterials Research)
    {
        "doi": "10.1186/s40824-023-00454-y",
        "publisher": "American Association for the Advancement of Science",
    },
    {
        "doi": "10.34133/bmr.0251",
        "publisher": "American Association for the Advancement of Science",
    },
    # De Gruyter (Nanophotonics)
    {"doi": "10.1515/nanoph-2017-0044", "publisher": "De Gruyter"},
    {"doi": "10.1515/nanoph-2020-0013", "publisher": "De Gruyter"},
    # PNAS (Proceedings of the National Academy of Sciences)
    {
        "doi": "10.1073/pnas.2020357118",
        "publisher": "National Academy of Sciences",
    },
    {
        "doi": "10.1073/pnas.1401033111",
        "publisher": "National Academy of Sciences",
    },
]
