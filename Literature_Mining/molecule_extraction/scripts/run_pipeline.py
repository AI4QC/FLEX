"""
CLI entrypoint for both test and full pipelines.

Usage examples (from repository root):

    # small test run
    python Literature_Mining/molecule_extraction/scripts/run_pipeline.py --mode test --cap_size 10

    # full run with default settings
    python Literature_Mining/molecule_extraction/scripts/run_pipeline.py --mode full

Arguments:
    --mode {test,full}          choose between test or full pipeline
    --doi_csv PATH              CSV file with DOIs (full mode, default: data/doi_list_seed.csv)
    --max_papers N              cap number of papers to process
    --max_chunks_per_paper N    cap chunks per paper (alias: --cap_size)
"""

import argparse
import logging
import sys
from pathlib import Path
from typing import List, Dict


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Output paths stay anchored to the molecule-extraction module directory, not the
# caller's working directory.
MODULE_DIR = Path(__file__).resolve().parents[1]

from Literature_Mining.molecule_extraction.src.pipeline_core import (  # noqa: E402
    TEST_DOIS,
    load_doi_list,
    run_pipeline,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("run_pipeline")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run fluorinated electrolyte mining pipeline.")
    parser.add_argument(
        "--mode",
        choices=["test", "full"],
        default="full",
        help="Pipeline mode: 'test' for a small run, 'full' for all DOIs.",
    )
    parser.add_argument(
        "--doi_csv",
        default="data/doi_list_seed.csv",
        help="CSV file with DOI list (used in full mode).",
    )
    parser.add_argument(
        "--max_papers",
        type=int,
        default=None,
        help="Optional cap on number of papers to process.",
    )
    parser.add_argument(
        "--max_chunks_per_paper",
        type=int,
        default=None,
        help="Cap on number of chunks processed per paper.",
    )
    parser.add_argument(
        "--cap_size",
        type=int,
        default=None,
        help="Alias for --max_chunks_per_paper.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    # Ensure all output paths live under the molecule-extraction folder, even when
    # this script is invoked from the repository root.
    def _abs(path: str) -> str:
        return str(MODULE_DIR / path)

    if args.mode == "test":
        doi_items: List[Dict[str, str]] = TEST_DOIS.copy()
        parsed_dir = _abs("processed_test")
        mol_out = _abs("data/llm/literature_testset_molecules_test.jsonl")
        prop_out = _abs("data/llm/literature_testset_properties_test.jsonl")
        default_max_chunks = 10
        request_interval = 3.0
    else:
        doi_items = load_doi_list(args.doi_csv)
        parsed_dir = _abs("processed")
        mol_out = _abs("data/llm/literature_testset_molecules_full.jsonl")
        prop_out = _abs("data/llm/literature_testset_properties_full.jsonl")
        default_max_chunks = 50
        request_interval = 2.0

    if args.max_papers is not None:
        doi_items = doi_items[: args.max_papers]

    max_chunks = args.max_chunks_per_paper or args.cap_size or default_max_chunks

    logger.info(
        "Running mode=%s with %d papers, max_chunks_per_paper=%d",
        args.mode,
        len(doi_items),
        max_chunks,
    )

    run_pipeline(
        doi_items=doi_items,
        parsed_dir=parsed_dir,
        molecules_output_path=mol_out,
        properties_output_path=prop_out,
        max_chunks_per_paper=max_chunks,
        request_interval=request_interval,
    )


if __name__ == "__main__":
    main()
