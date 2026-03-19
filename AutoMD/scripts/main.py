# script/main.py
#!/usr/bin/env python3
"""Unified entry point for AutoMD pipeline and SMILES fetching."""

import argparse
from pathlib import Path

from env_checker import EnvironmentChecker
from pipeline_manager import PipelineManager
from config import INPUT_DIR
from input_utils import PubChemSMILESFetcher


def build_cli():
    parser = argparse.ArgumentParser(description="AutoMD unified launcher")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("run", help="Run the MD pipeline")

    fetch_parser = subparsers.add_parser(
        "fetch-smi",
        help="Fetch SMILES from PubChem using a molecule-name list file",
    )
    fetch_parser.add_argument(
        "--names-file",
        type=Path,
        required=True,
        help="Text file containing molecule names, one per line",
    )
    fetch_parser.add_argument(
        "--output",
        type=Path,
        default=INPUT_DIR / "pubchem_batch.smi",
        help="Output .smi path (default: input/pubchem_batch.smi)",
    )
    fetch_parser.add_argument(
        "--canonical",
        action="store_true",
        help="Use CanonicalSMILES (default is IsomericSMILES)",
    )
    fetch_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite output .smi if it already exists",
    )

    analyze_parser = subparsers.add_parser(
        "analyze",
        help="Re-analyze completed work_dir trajectories and regenerate CSV summaries",
    )
    analyze_parser.add_argument(
        "--begin-ps",
        type=int,
        default=2000,
        help="Ignore initial trajectory before this time (ps), default: 2000",
    )
    analyze_parser.add_argument(
        "--sample-dt",
        type=int,
        default=20,
        help="Frame sampling interval for MSD/RDF analysis in ps, default: 20",
    )

    return parser


def main():
    parser = build_cli()
    args = parser.parse_args()

    if args.command in (None, "run"):
        EnvironmentChecker.run_checks()
        manager = PipelineManager()
        manager.run_pipeline()
        return

    if args.command == "fetch-smi":
        PubChemSMILESFetcher.fetch_to_smi(
            names_file=args.names_file,
            output_smi=args.output,
            use_isomeric=not args.canonical,
            overwrite=args.overwrite,
        )
        return

    if args.command == "analyze":
        manager = PipelineManager()
        manager.reanalyze_all(begin_ps=args.begin_ps, sample_dt_ps=args.sample_dt)
        return

    parser.print_help()

if __name__ == "__main__":
    main()
