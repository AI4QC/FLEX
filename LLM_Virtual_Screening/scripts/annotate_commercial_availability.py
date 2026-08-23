"""Annotate commercial availability for the top-N LLM shortlist pool.

The first pass is intentionally conservative. PubChem identity information is
used to obtain CID/CAS/synonyms and supplier-linked PubChem xrefs. A molecule is
not scored as commercially available from PubChem identity alone.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

import requests


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = ROOT / "LLM_Virtual_Screening/reports/shortlists/li_v6_avail_pool_r1/availability_template.csv"
DEFAULT_OUTPUT_DIR = ROOT / "LLM_Virtual_Screening/reports/availability/li_v6_avail_r1"
DEFAULT_CACHE_DIR = ROOT / "LLM_Virtual_Screening/reports/availability/cache_pubchem"

CAS_RE = re.compile(r"\b[1-9][0-9]{1,6}-[0-9]{2}-[0-9]\b")
VENDOR_DOMAIN_HINTS = {
    "aladdin-e.com": "Aladdin",
    "macklin.cn": "Macklin",
    "jk-sci.com": "J&K Scientific",
    "tansoole.com": "Titan/Tansoole",
    "bldpharm.com": "BLD Pharm",
    "bocsci.com": "BOC Sciences",
    "chemicalbook.com": "ChemicalBook",
    "sigmaaldrich.com": "Sigma-Aldrich",
    "merckmillipore.com": "Merck",
    "tcichemicals.com": "TCI",
    "combi-blocks.com": "Combi-Blocks",
    "astatechinc.com": "AstaTech",
    "ambinter.com": "Ambinter",
    "cymitquimica.com": "CymitQuimica",
    "rrscientific.com": "Ryan Scientific",
    "jhechem.com": "J&H Chemical",
    "chemtik.com": "ChemTik",
    "debyesci.com": "Debye Scientific",
    "musechem.com": "MuseChem",
    "thebiotek.com": "TheBioTek",
    "enaminestore.com": "Enamine",
    "molport.com": "MolPort",
    "vitasmlab.com": "Vitas-M Lab",
    "akosgmbh.de": "AKos",
    "labnetwork.com": "LabNetwork",
    "otavachemicals.com": "Otava",
    "trc-canada.com": "TRC",
    "benchchem.com": "BenchChem",
    "abcr.com": "abcr",
    "matrixscientific.com": "Matrix Scientific",
}
NON_VENDOR_DOMAIN_HINTS = (
    "patents.google.com",
    "patentscope.wipo.int",
    "comptox.epa.gov",
    "zinc.docking.org",
    "surechembl.org",
    "chemspider.com",
    "thomson-pharma.com",
    "nextbio.com",
    "nih.gov",
    "ibm.com",
    "wikipedia.org",
)

ANNOTATED_FIELDS = [
    "candidate_id",
    "smiles",
    "formula",
    "electrolyte_family",
    "selected_by_models",
    "model_count_in_topn",
    "best_model_rank",
    "best_model_rank_score_0to100",
    "availability_status",
    "availability_score_0to5",
    "supplier_name",
    "catalog_id",
    "purchasable_url",
    "purity",
    "package_size",
    "price_estimate",
    "lead_time",
    "shipping_constraints",
    "notes",
    "pubchem_cid",
    "pubchem_title",
    "cas_numbers",
    "synonym_count",
    "supplier_count",
    "evidence_count",
    "best_evidence_source",
    "best_evidence_url",
    "match_basis",
    "confidence",
    "needs_manual_review",
    "manual_search_urls",
]

EVIDENCE_FIELDS = [
    "candidate_id",
    "smiles",
    "pubchem_cid",
    "cas_numbers",
    "source",
    "vendor",
    "evidence_type",
    "url",
    "match_basis",
    "confidence",
]


def filesystem_path(path: Path) -> Path:
    resolved = path.resolve()
    if os.name != "nt":
        return resolved
    text = str(resolved)
    if text.startswith("\\\\?\\"):
        return Path(text)
    if text.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + text.lstrip("\\"))
    return Path("\\\\?\\" + text)


def csv_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (list, tuple, set)):
        return ";".join(str(item) for item in value)
    return str(value)


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with filesystem_path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    filesystem_path(path.parent).mkdir(parents=True, exist_ok=True)
    with filesystem_path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: csv_value(row.get(field, "")) for field in fieldnames})


def write_json(path: Path, data: dict[str, Any]) -> None:
    filesystem_path(path.parent).mkdir(parents=True, exist_ok=True)
    filesystem_path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def extract_cas_numbers(values: list[str]) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for value in values:
        for match in CAS_RE.findall(str(value)):
            if match not in seen:
                seen.add(match)
                found.append(match)
    return found


def cache_key(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]


class PubChemClient:
    def __init__(self, cache_dir: Path, timeout_sec: int, delay_sec: float) -> None:
        self.cache_dir = cache_dir
        self.timeout_sec = timeout_sec
        self.delay_sec = delay_sec
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": "Mozilla/5.0 ElectrolyteAvailabilityAnnotator/0.1",
                "Accept": "application/json,text/plain,*/*",
            }
        )
        filesystem_path(cache_dir).mkdir(parents=True, exist_ok=True)

    def request_json(self, method: str, url: str, cache_name: str, **kwargs: Any) -> dict[str, Any]:
        path = self.cache_dir / f"{cache_name}.json"
        if filesystem_path(path).exists():
            return json.loads(filesystem_path(path).read_text(encoding="utf-8"))
        response = self.session.request(method, url, timeout=self.timeout_sec, **kwargs)
        time.sleep(self.delay_sec)
        response.raise_for_status()
        data = response.json()
        filesystem_path(path).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return data

    def compound_identity(self, smiles: str) -> dict[str, Any]:
        key = cache_key(smiles)
        prop_url = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/smiles/property/Title,CanonicalSMILES,IsomericSMILES,IUPACName,MolecularFormula/JSON"
        prop = self.request_json("POST", prop_url, f"{key}_property", data={"smiles": smiles})
        props = prop.get("PropertyTable", {}).get("Properties", [])
        if not props:
            raise ValueError("PubChem property response contains no compound")
        first = props[0]
        cid = str(first.get("CID", ""))
        synonyms: list[str] = []
        if cid:
            syn_url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{cid}/synonyms/JSON"
            try:
                syn = self.request_json("GET", syn_url, f"{key}_synonyms")
                synonyms = [
                    str(item)
                    for item in syn.get("InformationList", {}).get("Information", [{}])[0].get("Synonym", [])
                    if str(item)
                ]
            except requests.HTTPError:
                synonyms = []
        return {
            "cid": cid,
            "title": first.get("Title") or first.get("IUPACName") or "",
            "iupac": first.get("IUPACName", ""),
            "canonical_smiles": first.get("CanonicalSMILES") or first.get("SMILES") or "",
            "formula": first.get("MolecularFormula", ""),
            "synonyms": synonyms,
            "cas_numbers": extract_cas_numbers(synonyms),
        }

    def supplier_evidence(self, identity: dict[str, Any], smiles: str) -> list[dict[str, str]]:
        cid = str(identity.get("cid", ""))
        if not cid:
            return []
        key = cache_key(f"{cid}:{smiles}:evidence")
        evidence: list[dict[str, str]] = []
        view_url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug_view/data/compound/{cid}/JSON"
        try:
            view = self.request_json("GET", view_url, f"{key}_view")
            if has_chemical_vendor_flag(view):
                evidence.append(
                    {
                        "source": "PubChem Chemical Vendors",
                        "vendor": "PubChem-listed vendor",
                        "evidence_type": "catalog_listing",
                        "url": f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}#section=Chemical-Vendors",
                        "match_basis": "pubchem_cid_vendor_section",
                        "confidence": "medium",
                    }
                )
        except requests.HTTPError:
            pass

        xref_url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{cid}/xrefs/SBURL/JSON"
        try:
            xref = self.request_json("GET", xref_url, f"{key}_sburl")
            urls = xref.get("InformationList", {}).get("Information", [{}])[0].get("SBURL", [])
            for url in urls:
                vendor = vendor_from_url(str(url))
                if not vendor:
                    continue
                evidence.append(
                    {
                        "source": "PubChem SBURL",
                        "vendor": vendor,
                        "evidence_type": "vendor_url",
                        "url": str(url),
                        "match_basis": "pubchem_cid_supplier_xref",
                        "confidence": "medium",
                    }
                )
        except requests.HTTPError:
            pass
        return deduplicate_evidence(evidence)


def has_chemical_vendor_flag(view_json: dict[str, Any]) -> bool:
    def walk(section: dict[str, Any]) -> bool:
        if section.get("TOCHeading") == "Chemical Vendors":
            for info in section.get("Information", []) or []:
                booleans = info.get("Value", {}).get("Boolean", [])
                if any(bool(item) for item in booleans):
                    return True
        return any(walk(sub) for sub in section.get("Section", []) or [])

    record = view_json.get("Record")
    return bool(record and walk(record))


def vendor_from_url(url: str) -> str:
    host = urlparse(url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if any(hint in host for hint in NON_VENDOR_DOMAIN_HINTS):
        return ""
    for domain, vendor in VENDOR_DOMAIN_HINTS.items():
        if domain in host:
            return vendor
    return ""


def deduplicate_evidence(evidence: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[tuple[str, str, str]] = set()
    rows: list[dict[str, str]] = []
    for row in evidence:
        key = (row.get("source", ""), row.get("vendor", ""), row.get("url", ""))
        if key in seen:
            continue
        seen.add(key)
        rows.append(row)
    return rows


def score_availability(evidence: list[dict[str, str]]) -> dict[str, str]:
    if not evidence:
        return {
            "availability_status": "no_supplier_evidence",
            "availability_score_0to5": "0",
            "needs_manual_review": "yes",
            "confidence": "low",
            "notes": "No supplier evidence found by automated pass.",
        }
    vendors = {row.get("vendor", "") for row in evidence if row.get("vendor", "") and row.get("vendor") != "PubChem-listed vendor"}
    has_vendor_section = any(row.get("source") == "PubChem Chemical Vendors" for row in evidence)
    if len(vendors) >= 2:
        return {
            "availability_status": "multiple_supplier_evidence",
            "availability_score_0to5": "4",
            "needs_manual_review": "yes",
            "confidence": "medium",
            "notes": "Multiple supplier/catalog links found; stock and price still need confirmation.",
        }
    if vendors or has_vendor_section:
        return {
            "availability_status": "catalog_supplier_evidence",
            "availability_score_0to5": "3",
            "needs_manual_review": "yes",
            "confidence": "medium",
            "notes": "Catalog/supplier evidence found; stock and price still need confirmation.",
        }
    return {
        "availability_status": "no_supplier_evidence",
        "availability_score_0to5": "0",
        "needs_manual_review": "yes",
        "confidence": "low",
        "notes": "No supplier evidence found by automated pass.",
    }


def manual_search_urls(cas_numbers: list[str], smiles: str, title: str) -> str:
    query = cas_numbers[0] if cas_numbers else (title or smiles)
    encoded = quote(query)
    return ";".join(
        [
            f"ChemicalBook=https://www.chemicalbook.com/Search.aspx?keyword={encoded}",
            f"Aladdin=https://www.aladdin-e.com/search?keywords={encoded}",
            f"Macklin=https://www.macklin.cn/search?keywords={encoded}",
            f"JKSci=https://www.jk-sci.com/search?keyword={encoded}",
            f"Tansoole=https://www.tansoole.com/search?keyword={encoded}",
            f"Sigma=https://www.sigmaaldrich.com/US/en/search/{encoded}",
            f"TCI=https://www.tcichemicals.com/search?text={encoded}",
            f"CombiBlocks=https://www.combi-blocks.com/cgi-bin/find.cgi?search={encoded}",
        ]
    )


def annotate_row_from_evidence(
    row: dict[str, str],
    identity: dict[str, Any],
    evidence: list[dict[str, str]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    score = score_availability(evidence)
    cas_numbers = list(identity.get("cas_numbers", []))
    suppliers = sorted({item.get("vendor", "") for item in evidence if item.get("vendor")})
    best = evidence[0] if evidence else {}
    annotated = dict(row)
    annotated.update(
        {
            "availability_status": score["availability_status"],
            "availability_score_0to5": score["availability_score_0to5"],
            "supplier_name": ";".join(suppliers),
            "catalog_id": "",
            "purchasable_url": best.get("url", ""),
            "purity": "",
            "package_size": "",
            "price_estimate": "",
            "lead_time": "",
            "shipping_constraints": "",
            "notes": score["notes"],
            "pubchem_cid": identity.get("cid", ""),
            "pubchem_title": identity.get("title", ""),
            "cas_numbers": ";".join(cas_numbers),
            "synonym_count": len(identity.get("synonyms", [])),
            "supplier_count": len(suppliers),
            "evidence_count": len(evidence),
            "best_evidence_source": best.get("source", ""),
            "best_evidence_url": best.get("url", ""),
            "match_basis": best.get("match_basis", "pubchem_identity_only" if identity.get("cid") else "unmatched"),
            "confidence": score["confidence"],
            "needs_manual_review": score["needs_manual_review"],
            "manual_search_urls": manual_search_urls(cas_numbers, row.get("smiles", ""), str(identity.get("title", ""))),
        }
    )
    evidence_rows = [
        {
            "candidate_id": row.get("candidate_id", ""),
            "smiles": row.get("smiles", ""),
            "pubchem_cid": identity.get("cid", ""),
            "cas_numbers": ";".join(cas_numbers),
            **item,
        }
        for item in evidence
    ]
    return annotated, evidence_rows


def annotate_rows(
    rows: list[dict[str, str]],
    client: PubChemClient,
    limit: int | None = None,
    output_dir: Path | None = None,
    checkpoint_every: int = 25,
    resume: bool = False,
    retry_errors: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    annotated_rows: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    error_rows: list[dict[str, Any]] = []
    active_rows = rows[:limit] if limit else rows
    completed_ids: set[str] = set()
    if resume and output_dir is not None:
        annotated_path = output_dir / "availability_annotated.csv"
        evidence_path = output_dir / "evidence.csv"
        error_path = output_dir / "errors.csv"
        retry_ids: set[str] = set()
        if filesystem_path(annotated_path).exists():
            annotated_rows = read_csv_rows(annotated_path)
            if retry_errors:
                retry_ids = {
                    row["candidate_id"]
                    for row in annotated_rows
                    if row.get("candidate_id") and row.get("availability_status") == "annotation_error"
                }
                annotated_rows = [row for row in annotated_rows if row.get("candidate_id") not in retry_ids]
            completed_ids = {row["candidate_id"] for row in annotated_rows if row.get("candidate_id")}
        if filesystem_path(evidence_path).exists():
            evidence_rows = read_csv_rows(evidence_path)
        if filesystem_path(error_path).exists():
            error_rows = read_csv_rows(error_path)
            if retry_errors and retry_ids:
                error_rows = [row for row in error_rows if row.get("candidate_id") not in retry_ids]
    remaining_rows = [row for row in active_rows if row.get("candidate_id") not in completed_ids]
    total = len(active_rows)
    for offset, row in enumerate(remaining_rows, start=1):
        index = len(completed_ids) + offset
        try:
            identity = client.compound_identity(row["smiles"])
            evidence = client.supplier_evidence(identity, row["smiles"])
            annotated, evidence_for_row = annotate_row_from_evidence(row, identity, evidence)
            annotated_rows.append(annotated)
            evidence_rows.extend(evidence_for_row)
        except Exception as exc:  # network/API evidence errors are audit rows, not silent blanks
            fallback_identity = {"cid": "", "title": "", "cas_numbers": [], "synonyms": []}
            annotated, _ = annotate_row_from_evidence(row, fallback_identity, [])
            annotated["availability_status"] = "annotation_error"
            annotated["availability_score_0to5"] = "0"
            annotated["notes"] = f"{type(exc).__name__}: {exc}"
            annotated_rows.append(annotated)
            error_rows.append(
                {
                    "candidate_id": row.get("candidate_id", ""),
                    "smiles": row.get("smiles", ""),
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                }
            )
        if index == 1 or index == total or index % 25 == 0:
            print(f"Annotated {index}/{total}")
        if output_dir is not None and checkpoint_every > 0 and (offset % checkpoint_every == 0 or index == total):
            write_csv(output_dir / "availability_annotated.csv", annotated_rows, ANNOTATED_FIELDS)
            write_csv(output_dir / "evidence.csv", evidence_rows, EVIDENCE_FIELDS)
            write_csv(output_dir / "errors.csv", error_rows, ["candidate_id", "smiles", "error_type", "error"])
    return annotated_rows, evidence_rows, error_rows


def write_report(path: Path, annotated: list[dict[str, Any]], evidence: list[dict[str, Any]], errors: list[dict[str, Any]]) -> None:
    status_counts = Counter(str(row.get("availability_status", "")) for row in annotated)
    score_counts = Counter(str(row.get("availability_score_0to5", "")) for row in annotated)
    lines = [
        "# Availability Annotation Report",
        "",
        "## Scope",
        "",
        "- Conservative automated pass using PubChem identity and supplier-linked evidence.",
        "- PubChem identity alone does not count as commercial availability.",
        "- Stock, price, purity, and lead time still require manual or provider-specific confirmation.",
        "",
        "## Counts",
        "",
        f"- Annotated rows: {len(annotated)}.",
        f"- Evidence rows: {len(evidence)}.",
        f"- Error rows: {len(errors)}.",
        "",
        "## Availability Status",
        "",
        "| status | count |",
        "| --- | ---: |",
    ]
    for status, count in status_counts.most_common():
        lines.append(f"| {status} | {count} |")
    lines.extend(["", "## Score Distribution", "", "| score | count |", "| ---: | ---: |"])
    for score, count in sorted(score_counts.items()):
        lines.append(f"| {score} | {count} |")
    lines.append("")
    filesystem_path(path.parent).mkdir(parents=True, exist_ok=True)
    filesystem_path(path).write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-csv", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--timeout-sec", type=int, default=30)
    parser.add_argument("--delay-sec", type=float, default=0.15)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--checkpoint-every", type=int, default=25)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--retry-errors",
        action="store_true",
        help="with --resume, retry rows previously marked annotation_error instead of treating them as complete",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    rows = read_csv_rows(args.input_csv)
    if not rows:
        raise ValueError(f"no rows in {args.input_csv}")
    client = PubChemClient(args.cache_dir, timeout_sec=args.timeout_sec, delay_sec=args.delay_sec)
    annotated, evidence, errors = annotate_rows(
        rows,
        client,
        limit=args.limit,
        output_dir=args.output_dir,
        checkpoint_every=args.checkpoint_every,
        resume=args.resume,
        retry_errors=args.retry_errors,
    )
    write_csv(args.output_dir / "availability_annotated.csv", annotated, ANNOTATED_FIELDS)
    write_csv(args.output_dir / "evidence.csv", evidence, EVIDENCE_FIELDS)
    write_csv(args.output_dir / "errors.csv", errors, ["candidate_id", "smiles", "error_type", "error"])
    manifest = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "input_csv": str(args.input_csv),
        "output_dir": str(args.output_dir),
        "cache_dir": str(args.cache_dir),
        "rows_input": len(rows),
        "rows_annotated": len(annotated),
        "rows_limited": args.limit,
        "resume": args.resume,
        "retry_errors": args.retry_errors,
        "checkpoint_every": args.checkpoint_every,
        "evidence_rows": len(evidence),
        "error_rows": len(errors),
        "scoring_policy": {
            "0": "no supplier evidence or annotation error",
            "3": "single catalog/supplier evidence or PubChem Chemical Vendors section",
            "4": "multiple supplier/catalog evidence",
            "5": "reserved for manually confirmed in-stock direct purchase; not assigned automatically",
        },
    }
    write_json(args.output_dir / "manifest.json", manifest)
    write_report(args.output_dir / "report.md", annotated, evidence, errors)
    print(f"Wrote {len(annotated)} annotated rows to {args.output_dir}")
    print(f"Evidence rows: {len(evidence)}; errors: {len(errors)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
