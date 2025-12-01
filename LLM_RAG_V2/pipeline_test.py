"""
Small-scale test pipeline.

This script:
- uses a small built-in list of DOIs (one each from Elsevier/Wiley/Springer by default);
- runs download -> parsing -> chunking -> LLM extraction -> output;
- is meant to validate configuration and logic before large-scale mining.
"""

import json
import logging
import os
from typing import Any, Dict, List

from chunking import build_text_chunks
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
from config import load_api_keys


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("pipeline_test")


TEST_DOIS: List[Dict[str, str]] = [
    # Example DOIs; I typically replace these with specific fluorinated electrolyte papers I care about.
    {"doi": "10.1016/j.ensm.2023.102948", "publisher": "Elsevier"},
    {"doi": "10.1002/aenm.202300001", "publisher": "Wiley"},
    {"doi": "10.1038/s41560-023-01234-x", "publisher": "Springer"},
]

OUTPUT_MOLECULES_TEST_PATH = "data/literature_testset_molecules_test.jsonl"
OUTPUT_PARSED_DIR = "processed_test"

# I set this via environment variable QWEN_VL_MODEL
DEFAULT_QWEN_VL_MODEL = os.environ.get("QWEN_VL_MODEL", "YOUR_QWEN_VL_MODEL_NAME")


def get_parsed_path(publisher: str, doi: str) -> str:
    """
    Build the path to the parsed JSON document used in the test run.
    """
    pub_norm = publisher.lower()
    safe_doi = doi.replace("/", "_").replace(":", "_")
    return os.path.join(OUTPUT_PARSED_DIR, pub_norm, f"{safe_doi}.json")


def download_and_parse_one(
    downloader: PublisherTDMDownloader,
    item: Dict[str, str],
) -> str:
    """
    Download and parse a single test DOI.
    """
    doi = item["doi"]
    publisher = item.get("publisher", "").strip()
    pub_lower = publisher.lower()

    parsed_path = get_parsed_path(publisher, doi)
    if os.path.exists(parsed_path):
        logger.info("[TEST] Parsed JSON already exists for %s (%s)", doi, publisher)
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
        raise ValueError(f"[TEST] Unknown publisher: {publisher} (doi={doi})")

    if not os.path.exists(parsed_path):
        raise RuntimeError(f"[TEST] Failed to parse and save document for {doi} ({publisher})")

    return parsed_path


def run_test_pipeline():
    """
    Run the small test pipeline and write a JSONL file of extracted molecules.
    """
    api_keys = load_api_keys()
    downloader = PublisherTDMDownloader(api_keys=api_keys, request_interval=3.0)

    client = create_siliconflow_client()
    model = DEFAULT_QWEN_VL_MODEL
    if model == "YOUR_QWEN_VL_MODEL_NAME":
        raise RuntimeError(
            "[TEST] Set QWEN_VL_MODEL to the desired Qwen-VL model name."
        )

    os.makedirs(os.path.dirname(OUTPUT_MOLECULES_TEST_PATH), exist_ok=True)

    all_records: List[Dict[str, Any]] = []

    for item in TEST_DOIS:
        doi = item["doi"]
        publisher = item.get("publisher", "")
        logger.info("[TEST] Processing paper: %s (%s)", doi, publisher)

        try:
            parsed_path = download_and_parse_one(downloader, item)
            parsed_doc = load_parsed_document(parsed_path)
            chunks = build_text_chunks(parsed_doc)
            logger.info("[TEST] Built %d chunks for %s", len(chunks), doi)

            # For testing I only use the first 10 chunks per paper
            records = extract_molecules_from_chunks(
                client=client,
                model=model,
                chunks=chunks,
                max_chunks=10,
            )
            logger.info("[TEST] LLM extracted %d records from %s", len(records), doi)
            all_records.extend(records)

        except Exception as exc:
            logger.error("[TEST] Failed processing %s (%s): %s", doi, publisher, exc)
            continue

    with open(OUTPUT_MOLECULES_TEST_PATH, "w", encoding="utf-8") as f:
        for rec in all_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    logger.info("[TEST] Saved test molecules dataset to %s", OUTPUT_MOLECULES_TEST_PATH)


if __name__ == "__main__":
    run_test_pipeline()

