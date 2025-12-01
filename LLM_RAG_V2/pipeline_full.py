"""
End-to-end mining pipeline.

This script:
- reads DOIs from data/doi_list_seed.csv;
- downloads full text XML/PDF via publisher TDM APIs;
- parses them into a unified JSON structure;
- builds text/table/figure chunks;
- calls SiliconFlow + Qwen-VL to extract fluorinated electrolyte molecules
  and their properties;
- aggregates results and writes them to data/literature_testset_molecules_full.jsonl.
"""

import csv
import json
import logging
import os
from typing import Any, Dict, List

from chunking import build_text_chunks
from config import load_api_keys
from extractors import extract_molecules_from_chunks
from llm_siliconflow import create_siliconflow_client
from parsers import (
    load_parsed_document,
    parse_elsevier_xml,
    parse_springer_xml,
    parse_wiley_pdf,
    save_parsed_document,
)
from publisher_tdm import PublisherTDMDownloader


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("pipeline_full")


DOI_CSV_PATH = os.environ.get("DOI_CSV_PATH", "data/doi_list_seed.csv")
OUTPUT_MOLECULES_PATH = "data/literature_testset_molecules_full.jsonl"
OUTPUT_PARSED_DIR = "processed"

# I set this via environment variable QWEN_VL_MODEL, e.g. "Qwen/Qwen-VL-Chat"
DEFAULT_QWEN_VL_MODEL = os.environ.get("QWEN_VL_MODEL", "YOUR_QWEN_VL_MODEL_NAME")


def load_doi_list(path: str = DOI_CSV_PATH) -> List[Dict[str, str]]:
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
            if not row.get("doi"):
                continue
            items.append(row)
    return items


def get_parsed_path(publisher: str, doi: str) -> str:
    """
    Build the path to the parsed JSON document for a given publisher and DOI.
    """
    pub_norm = publisher.lower()
    safe_doi = doi.replace("/", "_").replace(":", "_")
    return os.path.join(OUTPUT_PARSED_DIR, pub_norm, f"{safe_doi}.json")


def download_and_parse_one(
    downloader: PublisherTDMDownloader,
    item: Dict[str, str],
) -> str:
    """
    For a single DOI, download the full text and parse it into JSON.
    """
    doi = item["doi"]
    publisher = item.get("publisher", "").strip()
    pub_lower = publisher.lower()

    parsed_path = get_parsed_path(publisher, doi)
    if os.path.exists(parsed_path):
        logger.info("Parsed JSON already exists for %s (%s)", doi, publisher)
        return parsed_path

    raw_path = None
    if "elsevier" in pub_lower:
        raw_path = downloader.download_elsevier_xml(doi)
        if raw_path:
            parsed = parse_elsevier_xml(raw_path)
            parsed["doi"] = doi
            parsed["publisher"] = publisher
            save_parsed_document(parsed, parsed_path)
    elif "spring" in pub_lower:
        raw_path = downloader.download_springer_xml(doi)
        if raw_path:
            parsed = parse_springer_xml(raw_path)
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
        raise ValueError(f"Unknown publisher: {publisher} (doi={doi})")

    if not os.path.exists(parsed_path):
        raise RuntimeError(f"Failed to parse and save document for {doi} ({publisher})")

    return parsed_path


def aggregate_records(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Aggregate raw extraction records into unique molecules per paper.

    I use a simple key (paper_doi, molecule_name_raw, role) and merge
    evidence and numeric fields in a conservative way.
    """
    grouped: Dict[tuple, Dict[str, Any]] = {}

    for rec in records:
        key = (
            rec.get("paper_doi"),
            (rec.get("molecule_name_raw") or "").strip(),
            rec.get("role"),
        )
        if key not in grouped:
            grouped[key] = rec
            continue

        base = grouped[key]
        # merge evidence text
        ev1 = base.get("evidence_text") or ""
        ev2 = rec.get("evidence_text") or ""
        if ev2 and ev2 not in ev1:
            base["evidence_text"] = (ev1 + "\n" + ev2).strip()

        # merge numeric/property fields if base is empty
        for field in [
            "homo_eV",
            "lumo_eV",
            "band_gap_eV",
            "melting_point_C",
            "boiling_point_C",
            "flash_point_C",
            "viscosity_cP",
            "conductivity_mS_cm",
            "dielectric_constant",
            "density_g_cm3",
        ]:
            if base.get(field) in (None, "", 0) and rec.get(field) not in (None, "", 0):
                base[field] = rec[field]

    return list(grouped.values())


def run_full_pipeline():
    """
    Main entry point for full-scale mining.
    """
    api_keys = load_api_keys()
    downloader = PublisherTDMDownloader(api_keys=api_keys)

    doi_items = load_doi_list()
    logger.info("Loaded %d DOIs from %s", len(doi_items), DOI_CSV_PATH)

    client = create_siliconflow_client()
    model = DEFAULT_QWEN_VL_MODEL
    if model == "YOUR_QWEN_VL_MODEL_NAME":
        raise RuntimeError(
            "Set QWEN_VL_MODEL to the desired Qwen-VL model name "
            "(for example Qwen/Qwen-VL-Chat)."
        )

    os.makedirs(os.path.dirname(OUTPUT_MOLECULES_PATH), exist_ok=True)

    all_records: List[Dict[str, Any]] = []

    for item in doi_items:
        doi = item["doi"]
        publisher = item.get("publisher", "")
        logger.info("Processing paper: %s (%s)", doi, publisher)

        try:
            parsed_path = download_and_parse_one(downloader, item)
            parsed_doc = load_parsed_document(parsed_path)
            chunks = build_text_chunks(parsed_doc)
            logger.info("Built %d chunks for %s", len(chunks), doi)

            # Limit per-paper chunks to control cost
            records = extract_molecules_from_chunks(
                client=client,
                model=model,
                chunks=chunks,
                max_chunks=50,
            )
            logger.info("LLM extracted %d records from %s", len(records), doi)
            all_records.extend(records)

        except Exception as exc:
            logger.error("Failed processing %s (%s): %s", doi, publisher, exc)
            continue

    aggregated = aggregate_records(all_records)
    logger.info("After aggregation: %d unique molecule records", len(aggregated))

    with open(OUTPUT_MOLECULES_PATH, "w", encoding="utf-8") as f:
        for rec in aggregated:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    logger.info("Saved full molecules dataset to %s", OUTPUT_MOLECULES_PATH)


if __name__ == "__main__":
    run_full_pipeline()

