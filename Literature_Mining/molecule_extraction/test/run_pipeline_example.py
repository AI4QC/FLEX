"""
Minimal end-to-end example:
download a small multi-publisher TDM test set and run the LLM pipeline.

Usage (from repository root):

    python Literature_Mining/molecule_extraction/test/run_pipeline_example.py
"""

import logging
import os
import sys
from typing import Dict, List


SCRIPT_DIR = os.path.dirname(__file__)
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.doi_discovery import TDM_TEST_DOIS  # type: ignore  # noqa: E402
from src.pipeline_core import run_pipeline  # type: ignore  # noqa: E402


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("run_pipeline_example")


def main() -> None:
    """
    Run the full TDM + parsing + LLM extraction pipeline on the built-in
    multi-publisher test DOI set.
    """
    doi_items: List[Dict[str, str]] = TDM_TEST_DOIS.copy()

    # Ensure outputs are written under the molecule-extraction folder
    parsed_dir = os.path.join(ROOT_DIR, "processed_example")
    mol_out = os.path.join(ROOT_DIR, "data", "llm", "literature_testset_molecules_example.jsonl")
    prop_out = os.path.join(
        ROOT_DIR, "data", "llm", "literature_testset_properties_example.jsonl"
    )

    max_chunks_per_paper = 10
    request_interval = 3.0

    logger.info(
        "Running example pipeline on %d DOIs (multi-publisher test set)",
        len(doi_items),
    )

    run_pipeline(
        doi_items=doi_items,
        parsed_dir=parsed_dir,
        molecules_output_path=mol_out,
        properties_output_path=prop_out,
        max_chunks_per_paper=max_chunks_per_paper,
        request_interval=request_interval,
    )


if __name__ == "__main__":
    main()
