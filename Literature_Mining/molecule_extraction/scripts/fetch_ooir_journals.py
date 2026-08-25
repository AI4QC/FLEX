"""
Fetch top chemistry and materials-science journals from OOIR rankings
and build a journal whitelist for the molecule-extraction pipeline.

Sources (provided by user):
- Chemistry: https://ooir.org/journals.php?field=chemistry
- Materials: https://ooir.org/journals.php?field=Materials+science

Because OOIR blocks automated HTTP requests (403), this script does NOT
download the pages itself. Instead, you should:

1. Open the two URLs in a browser.
2. Save each page as an HTML file into this module's data directory, e.g.:
     Literature_Mining/molecule_extraction/data/ooir_chemistry.html
     Literature_Mining/molecule_extraction/data/ooir_materials.html
3. Then run this script.

The script will:
- parse journal names from the saved HTML files;
- merge and de-duplicate them;
- optionally look up a representative Crossref record per journal
  to infer the main publisher;
- write:
    data/journal_whitelist_ooir.csv
        columns: journal_name, field, publisher, selected

All journals from these two lists are marked selected=true by default.

Notes:
- Requires `requests` and `beautifulsoup4`.
"""

from __future__ import annotations

import csv
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import requests
from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
JOURNAL_DIR = DATA_DIR / "journals"

CROSSREF_JOURNALS_URL = "https://api.crossref.org/journals"
CROSSREF_WORKS_URL = "https://api.crossref.org/works"


@dataclass
class JournalEntry:
    name: str
    field: str
    issn: Optional[str] = None
    publisher: Optional[str] = None


def parse_ooir_page(html: str, field: str) -> List[JournalEntry]:
    """
    Parse an OOIR ranking page and extract journal names.

    The OOIR pages link each journal via URLs of the form
    `j.php?issn=...`. To be robust against layout changes, we simply
    collect all <a> elements whose href contains "j.php?issn=" and take
    their text as journal names.
    """
    soup = BeautifulSoup(html, "html.parser")

    entries: List[JournalEntry] = []
    for a in soup.find_all("a"):
        href = a.get("href") or ""
        if "j.php?issn=" not in href:
            continue
        name = a.get_text(strip=True)
        if not name:
            continue
        # Extract ISSN from the query string
        issn_part = href.split("issn=", 1)[-1]
        issn = issn_part.split("&", 1)[0].strip()
        issn = issn.upper() if issn else None
        entries.append(JournalEntry(name=name, field=field, issn=issn))
    return entries


def normalize_publisher(publisher_raw: Optional[str]) -> Optional[str]:
    """
    Light normalization of publisher names.

    For most cases, Crossref journals API already returns a clean
    publisher string (e.g. 'American Chemical Society'). We only
    standardize a few obvious patterns.
    """
    if not publisher_raw:
        return None

    pub = publisher_raw.strip()
    low = pub.lower()

    if "american chemical society" in low:
        return "American Chemical Society"
    if "royal society of chemistry" in low:
        return "Royal Society of Chemistry"
    if "springer nature" in low:
        return "Springer Nature"
    if "elsevier" in low:
        return "Elsevier"
    if "wiley" in low:
        return "Wiley"

    return pub


def infer_publisher_from_crossref_journal(entry: JournalEntry) -> Optional[str]:
    """
    Use Crossref journals API to infer the publisher for a journal
    based on its ISSN. If that fails or returns no publisher, fall
    back to the works API.
    """
    if not entry.issn:
        return None

    # First try the Crossref journals endpoint
    url = f"{CROSSREF_JOURNALS_URL}/{entry.issn}"
    try:
        resp = requests.get(url, timeout=30)
        if resp.status_code == 200:
            data = resp.json().get("message", {})
            publisher_raw = data.get("publisher")
            pub = normalize_publisher(publisher_raw)
            if pub:
                return pub
    except Exception:
        pass

    # Fallback: sniff publisher from recent works with this ISSN
    params = {
        "filter": f"issn:{entry.issn}",
        "sort": "published",
        "order": "desc",
        "rows": "10",
    }
    try:
        resp = requests.get(CROSSREF_WORKS_URL, params=params, timeout=30)
        resp.raise_for_status()
        msg = resp.json().get("message", {})
        items = msg.get("items") or []
        if not items:
            return None
        for item in items:
            publisher_raw = item.get("publisher")
            pub = normalize_publisher(publisher_raw)
            if pub:
                return pub
    except Exception:
        return None
    return None


def build_whitelist() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    JOURNAL_DIR.mkdir(parents=True, exist_ok=True)

    chem_path = DATA_DIR / "ooir_chemistry.html"
    mat_path = DATA_DIR / "ooir_materials.html"

    if not chem_path.exists() or not mat_path.exists():
        raise FileNotFoundError(
            "Local OOIR HTML files not found. Please:\n"
            f" 1) Open the OOIR chemistry page in a browser and save it as HTML to: {chem_path}\n"
            f" 2) Open the OOIR materials-science page and save it as HTML to: {mat_path}\n"
            "Then re-run this script."
        )

    print("[INFO] Loading OOIR chemistry rankings from local HTML...")
    chem_html = chem_path.read_text(encoding="utf-8", errors="ignore")
    chem_journals = parse_ooir_page(chem_html, field="chemistry")
    print(f"[INFO] Parsed {len(chem_journals)} chemistry journals from OOIR.")

    print("[INFO] Loading OOIR materials-science rankings from local HTML...")
    mat_html = mat_path.read_text(encoding="utf-8", errors="ignore")
    mat_journals = parse_ooir_page(mat_html, field="materials_science")
    print(f"[INFO] Parsed {len(mat_journals)} materials-science journals from OOIR.")

    # Use all journals from both pages as candidates.
    print(
        f"[INFO] Using all {len(chem_journals)} chemistry and "
        f"{len(mat_journals)} materials-science journals from OOIR."
    )

    # Merge and de-duplicate by normalized name
    merged: "OrderedDict[str, JournalEntry]" = OrderedDict()
    for entry in chem_journals + mat_journals:
        key = (entry.issn or entry.name).lower()
        if key not in merged:
            merged[key] = entry
        else:
            # if same journal appears under both fields, prefer marking as both
            if merged[key].field != entry.field:
                merged[key].field = merged[key].field + "+" + entry.field

    print(f"[INFO] After de-duplication: {len(merged)} unique journals.")

    # Infer publishers via Crossref (lightweight: one request per journal)
    for i, (key, entry) in enumerate(merged.items(), start=1):
        print(f"[INFO] ({i}/{len(merged)}) Inferring publisher for '{entry.name}' (ISSN={entry.issn})...")
        publisher = infer_publisher_from_crossref_journal(entry)
        entry.publisher = publisher
        # small delay to be polite to Crossref
        time.sleep(0.3)

    out_path = JOURNAL_DIR / "journal_whitelist_ooir.csv"
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["journal_name", "issn", "field", "publisher", "selected"])
        for entry in merged.values():
            writer.writerow(
                [
                    entry.name,
                    entry.issn or "",
                    entry.field,
                    entry.publisher or "",
                    "true",
                ]
            )

    print(f"[INFO] Wrote OOIR-based whitelist to {out_path}")
    print("[INFO] All entries are marked selected=true; you can manually edit if needed.")


if __name__ == "__main__":
    build_whitelist()
