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
            if not row.get("doi"):
                continue
            items.append(row)
    return items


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

    for item in doi_items:
        doi = item["doi"]
        publisher = item.get("publisher", "")
        logger.info("Processing paper: %s (%s)", doi, publisher)

        try:
            parsed_path = download_and_parse_one(downloader, item, parsed_dir)
            parsed_doc = load_parsed_document(parsed_path)
            chunks = build_text_chunks(parsed_doc)
            logger.info("Built %d chunks for %s", len(chunks), doi)

            records = extract_molecules_from_chunks(
                client=client,
                model=model,
                chunks=chunks,
                max_chunks=max_chunks_per_paper,
            )
            logger.info("LLM extracted %d records from %s", len(records), doi)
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
        "melting_point_C",
        "boiling_point_C",
        "flash_point_C",
        "viscosity_cP",
        "conductivity_mS_cm",
        "dielectric_constant",
        "density_g_cm3",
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
