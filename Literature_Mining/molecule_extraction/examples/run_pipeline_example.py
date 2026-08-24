"""
Minimal end-to-end example: download a small multi-publisher TDM test set and run
the LLM extraction pipeline.

WARNING: this is an example, not a test. It performs real publisher TDM downloads
and real, billed LLM calls. It needs valid institutional access and a funded
SILICONFLOW_API_KEY. Nothing under `tests/` behaves this way; see
`docs/repository_conventions.md`.

Usage (from repository root):

    python Literature_Mining/molecule_extraction/examples/run_pipeline_example.py
"""

import logging
import sys
from pathlib import Path
from typing import Dict, List


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Example outputs stay anchored to the molecule-extraction module directory.
MODULE_DIR = Path(__file__).resolve().parents[1]

from Literature_Mining.molecule_extraction.src.doi_discovery import TDM_TEST_DOIS  # noqa: E402
from Literature_Mining.molecule_extraction.src.pipeline_core import run_pipeline  # noqa: E402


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

    parsed_dir = str(MODULE_DIR / "processed_example")
    mol_out = str(MODULE_DIR / "data" / "llm" / "literature_testset_molecules_example.jsonl")
    prop_out = str(MODULE_DIR / "data" / "llm" / "literature_testset_properties_example.jsonl")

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
