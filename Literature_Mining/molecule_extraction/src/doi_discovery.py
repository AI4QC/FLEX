"""
DOI discovery utilities for literature molecule extraction.

This module contains:
    - OpenAlex-based DOI discovery helpers (called from scripts/doi_discovery.py)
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

try:
    # Optional: used to show a compact progress bar over journals.
    from tqdm import tqdm  # type: ignore
except Exception:  # pragma: no cover - tqdm is optional
    tqdm = None


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
JOURNAL_DIR = DATA_DIR / "journals"
DOI_DIR = DATA_DIR / "doi"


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
    whitelist_path = DATA_DIR / "journal_whitelist_ooir_filtered.csv"
    records = discover_dois_crossref_from_whitelist(whitelist_path)
    out_path = DATA_DIR / "doi_list_seed.csv"
    save_crossref_records(records, out_path)
    print(f"[INFO] Saved Crossref DOI seed list to {out_path}")


# ---------------------------------------------------------------------------
# OpenAlex-based discovery helpers
# ---------------------------------------------------------------------------

OPENALEX_WORKS_URL = "https://api.openalex.org/works"


OPENALEX_GENERAL_ELECTROLYTE_QUERIES: List[str] = [
    # Base electrolyte queries with explicit battery context
    '"liquid electrolyte" AND (lithium OR sodium OR "Li-ion" OR "Na-ion")',
    '"electrolyte solution" AND (lithium OR sodium)',
    '"non-aqueous electrolyte" AND battery',
    '"organic electrolyte" AND battery',
    '"high voltage electrolyte" AND battery',
    '"wide electrochemical window" AND electrolyte',
]

OPENALEX_FLUORO_ELECTROLYTE_QUERIES: List[str] = [
    # Level 1: generic fluorinated electrolyte descriptions
    '"fluorinated electrolyte" AND battery',
    '"fluorinated solvent" AND electrolyte',
    '"fluorinated co-solvent" AND electrolyte',
    '"fluorinated additive" AND electrolyte',
    '"fluorinated diluent" AND electrolyte',
    '"fluorine-containing electrolyte"',
    '"fluorinated interphase" AND electrolyte',
    # Level 2: chemical classes
    '"fluorinated carbonate" AND electrolyte',
    '"fluorinated ether" AND electrolyte',
    '"fluorinated ester" AND electrolyte',
    '"fluorinated phosphate" AND electrolyte',
    '"fluorinated carbamate" AND electrolyte',
    '"fluoroethylene carbonate"',
    '"difluoroethylene carbonate"',
    '"trifluoroethyl phosphate"',
    # Level 3: popular concepts (LHCE, anion-derived SEI, flame retardant)
    '"localized high concentration electrolyte" OR "LHCE"',
    '"fluorinated ether" AND "high voltage"',
    '"anion-derived SEI" AND fluorinated',
    '"flame retardant electrolyte" AND (lithium OR sodium)',
    # Level 4: frequent molecule acronyms with battery/electrolyte context
    'FEC AND electrolyte AND battery',
    'TTE AND electrolyte AND battery',
    'BTFE AND electrolyte',
    'HFE AND electrolyte',
    'TFEC AND electrolyte',
    'FEMC AND electrolyte',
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
        # we keep all works from year 2000 onwards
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
    """
    Classify an OpenAlex work into broad categories for filtering.

    Returns one of:
        - "target_fluorinated"  : likely fluorinated liquid electrolyte paper
        - "target_general"      : liquid electrolyte / battery paper (no explicit fluor)
        - "solid_noise"         : solid/polymer/gel electrolyte focused
        - "noise_field"         : electrocatalysis / supercapacitor / fuel cell, etc.
        - "unknown_context"     : not clearly a Li/Na battery electrolyte paper
    """
    title = (work.get("title") or "").lower()
    abstract = _reconstruct_abstract(work.get("abstract_inverted_index")).lower()
    concepts = [c.get("display_name", "").lower() for c in work.get("concepts") or []]
    full_text = f"{title} {abstract} {' '.join(concepts)} {source_query.lower()}"

    # 1) Field-level noise: supercapacitors, fuel cells, pure electrocatalysis, etc.
    noise_field_terms = [
        "supercapacitor",
        "super-capacitor",
        "fuel cell",
        "electrocatalysis",
        "electrocatalyst",
        "sensor",
        "solar cell",
    ]
    if any(k in full_text for k in noise_field_terms):
        # allow if the title explicitly mentions battery/cell; otherwise treat as noise
        if "battery" not in title and "cell" not in title:
            return "noise_field"

    # 2) Solid/polymer/gel electrolytes: we want to remove these from the liquid dataset.
    blacklist_phrases = [
        "solid-state electrolyte",
        "solid state electrolyte",
        "all-solid-state",
        "all solid-state",
        "polymer electrolyte",
        "polymeric electrolyte",
        "gel polymer",
        "gel electrolyte",
        "ceramic electrolyte",
        "composite electrolyte",
        "sulfide electrolyte",
        "glass electrolyte",
        "solvent-free electrolyte",
        "single-ion conducting",
    ]
    # avoid mis-classifying "solid electrolyte interphase (SEI)" as solid electrolyte
    if "solid electrolyte interphase" in full_text:
        full_text = full_text.replace("solid electrolyte interphase", "")

    if any(phrase in full_text for phrase in blacklist_phrases):
        # be strict when solid-state wording appears in title or concept names
        if any(phrase in title for phrase in blacklist_phrases):
            return "solid_noise"
        if any(any(phrase in c for phrase in blacklist_phrases) for c in concepts):
            return "solid_noise"

    # 3) Positive battery context: must clearly mention Li/Na batteries
    battery_terms = [
        "lithium",
        "sodium",
        "li-ion",
        "na-ion",
        "battery",
        "batteries",
        "cell",
    ]
    if not any(kw in full_text for kw in battery_terms):
        return "unknown_context"

    # 4) Final target categories
    if "fluor" in full_text or " fec " in f" {full_text} ":
        return "target_fluorinated"

    return "target_general"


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

    records: List[OpenAlexWorkRecord] = []
    seen_dois: Set[str] = set()

    queries = OPENALEX_GENERAL_ELECTROLYTE_QUERIES + OPENALEX_FLUORO_ELECTROLYTE_QUERIES

    journal_iter: Iterable[Dict[str, str]]
    if tqdm is not None:
        journal_iter = tqdm(
            journals,
            desc="OpenAlex DOI discovery",
            unit="journal",
        )
    else:
        journal_iter = journals

    for j in journal_iter:
        jname = j["journal_name"]
        issn = j["issn"]

        for q in queries:
            try:
                for work in _iterate_openalex(issn, q, max_works=300):
                    doi = work.get("doi")
                    if not doi:
                        continue
                    doi_key = doi.lower().strip()
                    if doi_key in seen_dois:
                        continue

                    category = _classify_openalex_work(work, q)
                    # keep only liquid/battery-relevant categories
                    if category not in ("target_fluorinated", "target_general"):
                        continue

                    # --- Publisher and journal name extraction (OpenAlex metadata) ---
                    primary_loc = work.get("primary_location") or {}
                    source = primary_loc.get("source") or {}

                    # Prefer host_organization_name (current OpenAlex field for publisher)
                    publisher = source.get("host_organization_name")

                    # Fallbacks: explicit publisher field, then legacy host_venue.publisher
                    if not publisher:
                        publisher = source.get("publisher")
                    if not publisher:
                        host_venue = work.get("host_venue") or {}
                        publisher = host_venue.get("publisher")

                    # Normalize to string (host_organization_name can be a list)
                    if isinstance(publisher, list):
                        publisher = "; ".join([str(p).strip() for p in publisher if p])
                    publisher = publisher or ""

                    # Journal name: prefer API display_name, fall back to whitelist name
                    journal_name = source.get("display_name") or jname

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
                # keep warnings for failed queries
                print(f"[WARN] OpenAlex query failed for {jname} / '{q}': {exc}")
                continue

            import time as _time

            _time.sleep(0.5)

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
    whitelist_path = JOURNAL_DIR / "journal_whitelist_ooir_filtered.csv"
    records = discover_dois_openalex_from_whitelist(whitelist_path)
    out_path = DOI_DIR / "doi_list_seed.csv"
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
    # RSC (Natural Product Reports / Chem. Soc. Rev.)
    {"doi": "10.1039/a707503k", "publisher": "Royal Society of Chemistry"},
    {"doi": "10.1039/b612600f", "publisher": "Royal Society of Chemistry"},
    {"doi": "10.1039/d2cs00873d", "publisher": "Royal Society of Chemistry"},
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
