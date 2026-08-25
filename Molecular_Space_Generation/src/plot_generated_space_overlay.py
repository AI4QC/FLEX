from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .config import make_default_config
from .io_utils import mkdir_path, read_csv, resolve_io_path
from .space_data import resolve_smiles_space_file


def _strategy_depth(strategy: str) -> str:
    for depth in ("open", "frontier", "boundary", "local"):
        if str(strategy).endswith(f"_{depth}"):
            return depth
    return "other"


def _load_projection(space_dir: Path) -> pd.DataFrame:
    config = make_default_config()
    config.space_dir = space_dir
    projection = read_csv(resolve_smiles_space_file(config, "smiles_transformer_projection.csv")).copy()
    required = {"analysis_id", "x", "y", "cluster_label"}
    missing = sorted(required - set(projection.columns))
    if missing:
        raise ValueError(f"SMILES Transformer projection lacks required columns: {missing}")
    projection["cluster_label"] = pd.to_numeric(projection["cluster_label"], errors="coerce").fillna(-1).astype(int)
    return projection


def build_overlay_table(selected_csv: Path, space_dir: Path) -> pd.DataFrame:
    selected = read_csv(selected_csv).copy()
    projection = _load_projection(space_dir)
    if "nearest_seed_smiles_transformer" not in selected.columns:
        raise ValueError("Selected CSV lacks nearest_seed_smiles_transformer; run remapping first.")
    selected["generation_depth"] = selected["target_strategy"].astype(str).map(_strategy_depth)
    overlay = selected.merge(
        projection[["analysis_id", "x", "y", "cluster_label"]],
        left_on="nearest_seed_smiles_transformer",
        right_on="analysis_id",
        how="left",
        suffixes=("", "_nearest_seed"),
    )
    overlay["plot_x"] = pd.to_numeric(overlay["x"], errors="coerce")
    overlay["plot_y"] = pd.to_numeric(overlay["y"], errors="coerce")
    return overlay


def write_overlay_reports(selected_csv: Path, space_dir: Path, output_dir: Path) -> tuple[Path, Path, Path]:
    mkdir_path(output_dir)
    projection = _load_projection(space_dir)
    overlay = build_overlay_table(selected_csv, space_dir)
    overlay_csv = output_dir / "generated_nearest_seed_overlay_points.csv"
    overlay.to_csv(resolve_io_path(overlay_csv), index=False)

    summary_cols = ["generation_depth", "target_strategy", "target_cluster", "smiles_transformer_cluster"]
    summary = (
        overlay.groupby(summary_cols, dropna=False)
        .agg(
            count=("smiles_canonical", "count"),
            mean_nearest_seed_similarity=("smiles_transformer_similarity", "mean"),
            mean_target_rank=("target_cluster_rank_in_smiles_space", "mean"),
            mean_selector_score=("selector_score", "mean"),
        )
        .reset_index()
        .sort_values("count", ascending=False)
    )
    summary_csv = output_dir / "generated_space_overlay_summary.csv"
    summary.to_csv(resolve_io_path(summary_csv), index=False)

    fig_path = output_dir / "generated_space_nearest_seed_overlay.png"
    _plot_overlay(projection, overlay, fig_path)
    return overlay_csv, summary_csv, fig_path


def _plot_overlay(projection: pd.DataFrame, overlay: pd.DataFrame, fig_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(9.2, 7.4), constrained_layout=True)
    non_noise = projection[projection["cluster_label"] != -1]
    noise = projection[projection["cluster_label"] == -1]
    if not noise.empty:
        ax.scatter(noise["x"], noise["y"], s=18, c="#c7c7c7", alpha=0.35, linewidths=0, label="original noise")
    scatter = ax.scatter(
        non_noise["x"],
        non_noise["y"],
        s=22,
        c=non_noise["cluster_label"],
        cmap="tab10",
        alpha=0.55,
        linewidths=0,
        label="original seeds",
    )
    valid = overlay[overlay["plot_x"].notna() & overlay["plot_y"].notna()].copy()
    depth_markers = {
        "local": "o",
        "boundary": "^",
        "frontier": "s",
        "open": "D",
        "other": "x",
    }
    rng = np.random.default_rng(17)
    for depth, marker in depth_markers.items():
        subset = valid[valid["generation_depth"] == depth]
        if subset.empty:
            continue
        jitter = rng.normal(0.0, 0.055, size=(len(subset), 2))
        ax.scatter(
            subset["plot_x"].to_numpy(dtype=float) + jitter[:, 0],
            subset["plot_y"].to_numpy(dtype=float) + jitter[:, 1],
            s=12,
            marker=marker,
            alpha=0.42,
            linewidths=0.2,
            edgecolors="#222222",
            label=f"generated {depth}",
        )
    ax.set_title("Generated Molecules Over Original SMILES Transformer Space")
    ax.set_xlabel("UMAP 1")
    ax.set_ylabel("UMAP 2")
    cbar = fig.colorbar(scatter, ax=ax, fraction=0.035, pad=0.02)
    cbar.set_label("Original cluster")
    ax.legend(loc="best", fontsize=8, frameon=True)
    fig.savefig(resolve_io_path(fig_path), dpi=220)
    plt.close(fig)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Plot generated molecules over original SMILES Transformer UMAP using nearest-seed coordinates.")
    parser.add_argument("--selected-csv", required=True)
    parser.add_argument("--space-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    overlay_csv, summary_csv, fig_path = write_overlay_reports(
        selected_csv=Path(args.selected_csv).resolve(),
        space_dir=Path(args.space_dir).resolve(),
        output_dir=Path(args.output_dir).resolve(),
    )
    print(f"overlay_csv={overlay_csv}")
    print(f"summary_csv={summary_csv}")
    print(f"figure={fig_path}")


if __name__ == "__main__":
    main()
