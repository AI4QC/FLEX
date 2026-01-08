"""
Core pipeline utilities shared by command-line scripts.

I keep all heavy lifting (download/parse/chunk/extract/aggregate) here so
that different entrypoints (test vs full runs) only differ by parameters.
"""

import csv
import json
import logging
import os
from typing import Any, Dict, Iterable, List

try:
    from tqdm import tqdm
except Exception:  # pragma: no cover - optional dependency
    tqdm = None

from .chunking import build_text_chunks
from .config import load_api_keys
from .extractors import extract_molecules_from_chunks
from .llm_siliconflow import create_siliconflow_client
from .parsers import (
    load_parsed_document,
    parse_elsevier_xml,
    parse_springer_xml,
    parse_wiley_pdf,
    save_parsed_document,
)
from .publisher_tdm import PublisherTDMDownloader


logger = logging.getLogger(__name__)


TEST_DOIS: List[Dict[str, str]] = [
    # Example DOIs; I typically replace these with specific fluorinated electrolyte papers I care about.
    {"doi": "10.1016/j.ensm.2023.102948", "publisher": "Elsevier"},
    {"doi": "10.1002/aenm.202300001", "publisher": "Wiley"},
    {"doi": "10.1038/s41560-023-01234-x", "publisher": "Springer"},
]


def _normalize_doi(doi: str) -> str:
    """
    Normalize DOI strings to a canonical form, stripping common URL/prefix
    wrappers such as 'https://doi.org/' or 'doi:'.
    """
    if not doi:
        return ""
    d = doi.strip()
    prefixes = [
        "https://doi.org/",
        "http://doi.org/",
        "https://dx.doi.org/",
        "http://dx.doi.org/",
    ]
    for p in prefixes:
        if d.lower().startswith(p):
            d = d[len(p) :]
            break
    if d.lower().startswith("doi:"):
        d = d[4:]
    return d.strip()


def load_doi_list(path: str) -> List[Dict[str, str]]:
    """
    Load DOIs and publisher information from a CSV file.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"DOI list file not found: {path} (expect columns doi,publisher,priority)"
        )
    items: List[Dict[str, str]] = []
    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            raw_doi = (row.get("doi") or "").strip()
            doi_norm = _normalize_doi(raw_doi)
            if not doi_norm:
                continue
            row["doi"] = doi_norm
            items.append(row)
    return items


def process_xml_images(
    parsed_doc: Dict[str, Any],
    downloader: PublisherTDMDownloader,
    base_dir: str,
) -> None:
    """
    For XML-based documents (Elsevier/Springer), iterate over figures,
    download missing images via the appropriate API/URL, and attach a
    local image_path so downstream components can perform multimodal
    analysis.
    """
    doi = parsed_doc.get("doi")
    if not doi:
        return

    publisher = (parsed_doc.get("publisher") or "").lower()
    figures = parsed_doc.get("figures") or []
    if not figures:
        return

    safe_doi = doi.replace("/", "_").replace(":", "_")
    image_dir = os.path.join(base_dir, "images", safe_doi)
    os.makedirs(image_dir, exist_ok=True)

    updated_count = 0
    for fig in figures:
        # Skip if we already have a valid local image path.
        existing_path = fig.get("image_path")
        if isinstance(existing_path, str) and os.path.exists(existing_path):
            continue

        fig_id = fig.get("id", "fig")
        local_filename = f"{fig_id}.jpg"
        local_path = os.path.join(image_dir, local_filename)
        success = False

        # 1) Elsevier: use image_ref with the Object API.
        if "elsevier" in publisher and fig.get("image_ref"):
            success = downloader.download_elsevier_image(
                doi=doi,
                image_ref=fig["image_ref"],
                out_path=local_path,
            )

        # 2) Springer (or any XML with image_url)
        elif fig.get("image_url"):
            success = downloader.download_image_generic(
                url=fig["image_url"],
                out_path=local_path,
            )

        if success:
            fig["image_path"] = local_path
            fig.setdefault("context_type", "figure")
            updated_count += 1

    if updated_count > 0:
        logger.info("Retrieved %d images for XML DOI %s", updated_count, doi)


def get_parsed_path(base_dir: str, publisher: str, doi: str) -> str:
    """
    Build the path to the parsed JSON document for a given publisher and DOI.
    """
    pub_norm = publisher.lower()
    safe_doi = doi.replace("/", "_").replace(":", "_")
    return os.path.join(base_dir, pub_norm, f"{safe_doi}.json")


def download_and_parse_one(
    downloader: PublisherTDMDownloader,
    item: Dict[str, str],
    parsed_dir: str,
) -> str:
    """
    Download and parse a single DOI, returning the parsed JSON path.
    """
    doi = item["doi"]
    publisher = item.get("publisher", "").strip()
    pub_lower = publisher.lower()

    parsed_path = get_parsed_path(parsed_dir, publisher, doi)
    if os.path.exists(parsed_path):
        logger.info("Parsed JSON already exists for %s (%s)", doi, publisher)
        return parsed_path

    raw_path: str | None = None
    if "elsevier" in pub_lower:
        # For Elsevier, rely on the official XML TDM API.
        # Crossref TDM links often point back to the XML endpoint
        # (not a true PDF), which is not suitable for PDF parsing.
        raw_path = downloader.download_elsevier_xml(doi)
        if raw_path:
            parsed = parse_elsevier_xml(raw_path)
            parsed["doi"] = doi
            parsed["publisher"] = publisher
            save_parsed_document(parsed, parsed_path)
    elif "spring" in pub_lower:
        # For Springer, many PAM XML records do not contain full body text.
        # To keep behavior consistent with Wiley / RSC / ACS, prefer the
        # Crossref TDM PDF route and parse text from the PDF.
        raw_path = downloader.download_springer_pdf_via_crossref(doi)
        if raw_path:
            parsed = parse_wiley_pdf(raw_path)
            parsed["doi"] = doi
            parsed["publisher"] = publisher
            save_parsed_document(parsed, parsed_path)
    elif "wiley" in pub_lower:
        raw_path = downloader.download_wiley_pdf(doi)
        if raw_path:
            parsed = parse_wiley_pdf(raw_path)
            parsed["doi"] = doi
            parsed["publisher"] = publisher
            save_parsed_document(parsed, parsed_path)
    else:
        # Fallback: use the generic fulltext downloader and parse PDF text.
        raw_path = downloader.download_fulltext(doi, publisher)
        if raw_path and raw_path.lower().endswith(".pdf"):
            parsed = parse_wiley_pdf(raw_path)
            parsed["doi"] = doi
            parsed["publisher"] = publisher
            # Override generic source label for clarity
            parsed["source"] = pub_lower or "unknown"
            save_parsed_document(parsed, parsed_path)

    if not os.path.exists(parsed_path):
        raise RuntimeError(f"Failed to parse and save document for {doi} ({publisher})")

    return parsed_path


def aggregate_records(records: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Aggregate raw extraction records into unique molecules per paper.

    I use a simple key (paper_doi, molecule_name_raw, role) and merge
    evidence and numeric fields in a conservative way.
    """
    grouped: Dict[tuple, Dict[str, Any]] = {}

    for rec in records:
        name_for_key = (
            (rec.get("molecule_name_full") or "").strip()
            or (rec.get("molecule_name_raw") or "").strip()
        )
        key = (
            rec.get("paper_doi"),
            name_for_key,
            rec.get("role"),
        )
        if key not in grouped:
            grouped[key] = rec
            continue

        base = grouped[key]
        ev1 = base.get("evidence_text") or ""
        ev2 = rec.get("evidence_text") or ""
        if ev2 and ev2 not in ev1:
            base["evidence_text"] = (ev1 + "\n" + ev2).strip()

        # Merge simple numeric fields conservatively: keep the first non-empty value.
        for field in ["homo_eV", "lumo_eV", "band_gap_eV"]:
            if base.get(field) in (None, "", 0) and rec.get(field) not in (None, "", 0):
                base[field] = rec[field]

        # Merge structured physical-property objects (value/unit/condition).
        for field in [
            "melting_point",
            "boiling_point",
            "flash_point",
            "viscosity",
            "conductivity",
            "dielectric_constant",
            "density",
        ]:
            if not base.get(field) and rec.get(field):
                base[field] = rec[field]

    return list(grouped.values())


def run_pipeline(
    doi_items: List[Dict[str, str]],
    parsed_dir: str,
    molecules_output_path: str,
    properties_output_path: str,
    max_chunks_per_paper: int,
    request_interval: float = 2.0,
) -> None:
    """
    Generic pipeline entrypoint.

    doi_items: list of {"doi": ..., "publisher": ...}
    parsed_dir: where parsed JSON documents are stored
    output_path: JSONL file containing aggregated molecule records
    max_chunks_per_paper: cap on number of chunks processed per paper
    request_interval: delay between TDM requests (seconds)
    """
    api_keys = load_api_keys()
    downloader = PublisherTDMDownloader(api_keys=api_keys, request_interval=request_interval)

    client = create_siliconflow_client()
    model = os.environ.get("QWEN_VL_MODEL", "YOUR_QWEN_VL_MODEL_NAME")
    if model == "YOUR_QWEN_VL_MODEL_NAME":
        raise RuntimeError(
            "Set QWEN_VL_MODEL to the desired Qwen-VL model name "
            "(for example Qwen/Qwen-VL-Chat)."
        )

    os.makedirs(os.path.dirname(molecules_output_path), exist_ok=True)
    os.makedirs(os.path.dirname(properties_output_path), exist_ok=True)

    all_records: List[Dict[str, Any]] = []

    iterator: Iterable[Dict[str, str]]
    if tqdm is not None:
        iterator = tqdm(doi_items, desc="LLM extraction", unit="paper")
    else:
        iterator = doi_items

    for item in iterator:
        doi = item["doi"]
        publisher = item.get("publisher", "")
        logger.debug("Processing paper: %s (%s)", doi, publisher)

        try:
            parsed_path = download_and_parse_one(downloader, item, parsed_dir)
            parsed_doc = load_parsed_document(parsed_path)

            # For Elsevier XML-based sources, attempt to retrieve
            # associated figure images and attach local paths before
            # chunking.
            if "elsevier" in publisher.lower():
                process_xml_images(parsed_doc, downloader, parsed_dir)
                save_parsed_document(parsed_doc, parsed_path)

            chunks = build_text_chunks(parsed_doc)
            logger.debug("Built %d chunks for %s", len(chunks), doi)

            records = extract_molecules_from_chunks(
                client=client,
                model=model,
                chunks=chunks,
                max_chunks=max_chunks_per_paper,
            )
            logger.debug("LLM extracted %d records from %s", len(records), doi)
            all_records.extend(records)

        except Exception as exc:
            logger.error("Failed processing %s (%s): %s", doi, publisher, exc)
            continue

    aggregated = aggregate_records(all_records)
    logger.info("After aggregation: %d unique molecule records", len(aggregated))

    # Split into a simple molecule file (names + SMILES) and a properties file.
    id_fields = [
        "paper_doi",
        "molecule_name_raw",
        "molecule_name_full",
        "role",
    ]
    prop_fields = [
        "homo_eV",
        "lumo_eV",
        "band_gap_eV",
        "esp_description",
        "melting_point",
        "boiling_point",
        "flash_point",
        "viscosity",
        "conductivity",
        "dielectric_constant",
        "density",
    ]

    with open(molecules_output_path, "w", encoding="utf-8") as f_mol, open(
        properties_output_path, "w", encoding="utf-8"
    ) as f_prop:
        for rec in aggregated:
            # Basic molecule entry: full name + SMILES
            mol_entry = {
                "paper_doi": rec.get("paper_doi"),
                "molecule_name_full": rec.get("molecule_name_full")
                or rec.get("molecule_name_raw"),
                "molecule_name_raw": rec.get("molecule_name_raw"),
                "smiles": rec.get("smiles"),
                "role": rec.get("role"),
            }
            f_mol.write(json.dumps(mol_entry, ensure_ascii=False) + "\n")

            # Properties entry: keep ID fields + property fields
            prop_entry: Dict[str, Any] = {}
            for field in id_fields:
                prop_entry[field] = rec.get(field)
            for field in prop_fields:
                prop_entry[field] = rec.get(field)
            f_prop.write(json.dumps(prop_entry, ensure_ascii=False) + "\n")

    logger.info("Saved molecule list to %s", molecules_output_path)
    logger.info("Saved properties dataset to %s", properties_output_path)
