from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path

from .io_utils import mkdir_path, path_exists, read_json, resolve_io_path, write_json


METHOD_DIR_MAP = {
    "ecfp": "ecfp",
    "smiles_transformer": "st",
    "gnn": "gnn",
}


def _copy_file(src: Path, dst: Path) -> None:
    if not path_exists(src):
        raise FileNotFoundError(src)
    mkdir_path(dst.parent)
    shutil.copy2(resolve_io_path(src), resolve_io_path(dst))


def _copy_tree(src: Path, dst: Path) -> None:
    if not path_exists(src):
        raise FileNotFoundError(src)
    if path_exists(dst):
        shutil.rmtree(resolve_io_path(dst))

    src_io = resolve_io_path(src)
    for root, _dirs, files in os.walk(src_io):
        relative_root = os.path.relpath(root, src_io)
        dst_root = dst if relative_root == "." else dst / relative_root
        mkdir_path(dst_root)
        for filename in files:
            src_file = Path(root) / filename
            dst_file = dst_root / filename
            shutil.copy2(str(src_file), resolve_io_path(dst_file))


def publish_generation_space(raw_space_dir: Path, output_space_dir: Path) -> None:
    raw_space_dir = raw_space_dir.resolve()
    output_space_dir = output_space_dir.resolve()
    data_dir = output_space_dir / "data"
    mkdir_path(data_dir)

    for filename in [
        "analysis_dataset.csv",
        "dataset_summary.json",
        "method_summary.json",
        "cross_space_summary.csv",
        "cross_space_summary.json",
        "cross_space_neighbor_overlap_by_molecule.csv",
        "expansion_region_suggestions.csv",
        "expansion_region_summary.json",
        "analysis_report.md",
    ]:
        src = raw_space_dir / filename
        if path_exists(src):
            _copy_file(src, data_dir / filename)

    method_summary = read_json(raw_space_dir / "method_summary.json")
    available_methods = {str(item.get("name", "")) for item in method_summary.get("methods", [])}
    for method_name, published_name in METHOD_DIR_MAP.items():
        if method_name not in available_methods:
            continue
        _copy_tree(raw_space_dir / method_name, data_dir / published_name)

    quality_src = raw_space_dir / "quality_assessment"
    if path_exists(quality_src):
        _copy_tree(quality_src, data_dir / "quality_assessment")

    write_json(
        {
            "raw_space_dir": str(raw_space_dir),
            "output_space_dir": str(output_space_dir),
            "layout": "generation_space_v1",
            "data_dir": str(data_dir),
            "method_dirs": {method: str(data_dir / name) for method, name in METHOD_DIR_MAP.items() if method in available_methods},
        },
        output_space_dir / "generation_space_manifest.json",
    )


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Publish raw space_analysis output into the layout expected by Molecular_Space_Generation.")
    parser.add_argument("--raw-space-dir", required=True)
    parser.add_argument("--output-space-dir", required=True)
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    publish_generation_space(Path(args.raw_space_dir), Path(args.output_space_dir))
    print(f"published {Path(args.output_space_dir).resolve()}")


if __name__ == "__main__":
    main()
