from __future__ import annotations

import argparse
import colorsys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .config import make_default_config
from .io_utils import mkdir_path, read_csv, resolve_io_path
from .space_data import resolve_smiles_space_file


BASE_CLUSTER_PALETTE = [
    "#1f77b4",
    "#ff7f0e",
    "#2ca02c",
    "#d62728",
    "#9467bd",
    "#8c564b",
    "#e377c2",
    "#7f7f7f",
    "#bcbd22",
    "#17becf",
    "#4e79a7",
    "#f28e2b",
    "#59a14f",
    "#e15759",
    "#76b7b2",
    "#edc948",
    "#b07aa1",
    "#9c755f",
    "#bab0ac",
]


@dataclass(frozen=True)
class SelectedStage:
    label: str
    csv_path: Path


def _parse_labeled_path(value: str, option_name: str) -> Tuple[str, Path]:
    if "=" not in value:
        raise ValueError(f"{option_name} expects LABEL=PATH, got: {value}")
    label, path = value.split("=", 1)
    label = label.strip()
    path = path.strip().strip('"')
    if not label:
        raise ValueError(f"{option_name} label is empty: {value}")
    return label, Path(path)


def _configure_matplotlib() -> None:
    mpl.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans", "sans-serif"],
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
            "font.size": 7.0,
            "axes.spines.right": False,
            "axes.spines.top": False,
            "axes.linewidth": 0.65,
            "axes.labelsize": 7.2,
            "axes.titlesize": 8.0,
            "xtick.labelsize": 6.4,
            "ytick.labelsize": 6.4,
            "legend.frameon": False,
            "savefig.dpi": 600,
        }
    )


def _adjust_lightness(hex_color: str, amount: float) -> str:
    hex_color = hex_color.strip().lstrip("#")
    r, g, b = [int(hex_color[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    l = max(0.0, min(1.0, amount))
    r2, g2, b2 = colorsys.hls_to_rgb(h, l, s)
    return "#{:02x}{:02x}{:02x}".format(int(r2 * 255), int(g2 * 255), int(b2 * 255))


def _cluster_color(cluster_label: int, stage_level: float) -> str:
    if int(cluster_label) < 0:
        return "#C7CDD6"
    base = BASE_CLUSTER_PALETTE[int(cluster_label) % len(BASE_CLUSTER_PALETTE)]
    return _adjust_lightness(base, stage_level)


def _load_reference_projection(reference_space_dir: Path) -> pd.DataFrame:
    config = make_default_config()
    config.space_dir = reference_space_dir.resolve()
    projection = read_csv(resolve_smiles_space_file(config, "smiles_transformer_projection.csv")).copy()
    required = {"analysis_id", "smiles_canonical", "x", "y", "cluster_label"}
    missing = sorted(required - set(projection.columns))
    if missing:
        raise ValueError(f"Reference projection lacks required columns: {missing}")
    projection["smiles_canonical"] = projection["smiles_canonical"].astype(str)
    projection["x"] = pd.to_numeric(projection["x"], errors="coerce")
    projection["y"] = pd.to_numeric(projection["y"], errors="coerce")
    projection["cluster_label"] = pd.to_numeric(projection["cluster_label"], errors="coerce").fillna(-1).astype(int)
    return projection.dropna(subset=["x", "y"]).copy()


def _load_stage_smiles(stage: SelectedStage) -> set[str]:
    df = read_csv(stage.csv_path)
    if df.empty or "smiles_canonical" not in df.columns:
        return set()
    if "rule_pass" in df.columns:
        df = df[df["rule_pass"].astype(str).str.lower().isin({"true", "1"})].copy()
    if "pubchem_status" in df.columns:
        df = df[df["pubchem_status"].astype(str) == "found"].copy()
    return set(df["smiles_canonical"].dropna().astype(str))


def build_fixed_reference_points(
    reference_space_dir: Path,
    selected_stages: Iterable[SelectedStage],
) -> pd.DataFrame:
    projection = _load_reference_projection(reference_space_dir)
    stage_by_smiles: Dict[str, str] = {}
    for stage in selected_stages:
        for smiles in _load_stage_smiles(stage):
            stage_by_smiles.setdefault(smiles, stage.label)
    projection["molecule_stage"] = projection["smiles_canonical"].map(stage_by_smiles).fillna("basis_822")
    projection["is_selected"] = projection["molecule_stage"] != "basis_822"
    return projection


def build_cluster_centers(points: pd.DataFrame) -> pd.DataFrame:
    centers = (
        points[points["cluster_label"] >= 0]
        .groupby("cluster_label", as_index=False)
        .agg(
            center_x=("x", "mean"),
            center_y=("y", "mean"),
            n_molecules=("analysis_id", "count"),
        )
        .sort_values("cluster_label")
    )
    return centers


def _stage_lightness_map(stages: List[str]) -> Dict[str, float]:
    generated = [stage for stage in stages if stage != "basis_822"]
    mapping = {"basis_822": 0.28}
    if generated:
        values = np.linspace(0.44, 0.76, len(generated))
        mapping.update({stage: float(value) for stage, value in zip(generated, values)})
    return mapping


def plot_fixed_reference(points: pd.DataFrame, centers: pd.DataFrame, output_prefix: Path) -> None:
    _configure_matplotlib()
    stages = ["basis_822"] + sorted(stage for stage in points["molecule_stage"].dropna().unique() if stage != "basis_822")
    stage_lightness = _stage_lightness_map(stages)

    fig, ax = plt.subplots(figsize=(7.2, 5.2), constrained_layout=True)
    noise = points[points["cluster_label"] < 0]
    if not noise.empty:
        ax.scatter(noise["x"], noise["y"], s=5, c="#D4D8DF", alpha=0.22, linewidths=0, rasterized=True)

    for stage in stages:
        subset = points[(points["molecule_stage"] == stage) & (points["cluster_label"] >= 0)].copy()
        if subset.empty:
            continue
        colors = [_cluster_color(int(label), stage_lightness[stage]) for label in subset["cluster_label"]]
        alpha = 0.72 if stage == "basis_822" else 0.62
        size = 9 if stage == "basis_822" else 13
        zorder = 2 if stage == "basis_822" else 3 + stages.index(stage)
        ax.scatter(
            subset["x"],
            subset["y"],
            s=size,
            c=colors,
            alpha=alpha,
            linewidths=0,
            rasterized=True,
            zorder=zorder,
            label=stage,
        )

    for row in centers.to_dict(orient="records"):
        label = int(row["cluster_label"])
        ax.scatter(
            row["center_x"],
            row["center_y"],
            s=74,
            marker="X",
            c=[_cluster_color(label, 0.24)],
            edgecolors="white",
            linewidths=0.8,
            zorder=20,
        )
        ax.text(
            row["center_x"],
            row["center_y"],
            str(label),
            ha="center",
            va="center",
            fontsize=5.4,
            color="white",
            zorder=21,
        )

    ax.set_title("Stage-wise expansion in a fixed SMILES Transformer UMAP space", loc="left", fontweight="bold")
    ax.set_xlabel("Reference UMAP 1")
    ax.set_ylabel("Reference UMAP 2")
    ax.tick_params(length=2.5, width=0.55)

    stage_handles = [
        plt.Line2D(
            [0],
            [0],
            marker="o",
            color="none",
            markerfacecolor=str(stage_lightness[stage]),
            markeredgecolor="none",
            markersize=5.0,
            label=stage,
        )
        for stage in stages
    ]
    center_handle = plt.Line2D(
        [0],
        [0],
        marker="X",
        color="none",
        markerfacecolor="#333333",
        markeredgecolor="white",
        markersize=6.2,
        label="cluster center",
    )
    ax.legend(handles=stage_handles + [center_handle], loc="upper left", bbox_to_anchor=(1.01, 1.0), title="Stage depth")

    mkdir_path(output_prefix.parent)
    fig.savefig(resolve_io_path(output_prefix.with_suffix(".svg")), bbox_inches="tight")
    fig.savefig(resolve_io_path(output_prefix.with_suffix(".pdf")), bbox_inches="tight")
    fig.savefig(resolve_io_path(output_prefix.with_suffix(".png")), dpi=600, bbox_inches="tight")
    plt.close(fig)


def write_outputs(reference_space_dir: Path, selected_stages: List[SelectedStage], output_dir: Path) -> Dict[str, Path]:
    mkdir_path(output_dir)
    points = build_fixed_reference_points(reference_space_dir, selected_stages)
    centers = build_cluster_centers(points)
    points_csv = output_dir / "fixed_reference_stage_points.csv"
    centers_csv = output_dir / "fixed_reference_cluster_centers.csv"
    points.to_csv(resolve_io_path(points_csv), index=False)
    centers.to_csv(resolve_io_path(centers_csv), index=False)
    prefix = output_dir / "fixed_reference_stage_evolution"
    plot_fixed_reference(points, centers, prefix)
    return {
        "points_csv": points_csv,
        "centers_csv": centers_csv,
        "svg": prefix.with_suffix(".svg"),
        "pdf": prefix.with_suffix(".pdf"),
        "png": prefix.with_suffix(".png"),
    }


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Plot stage-wise expansion on one fixed reference SMILES Transformer UMAP. "
            "Cluster hue is retained and stage depth is encoded by lightness."
        )
    )
    parser.add_argument("--reference-space", required=True)
    parser.add_argument("--selected", action="append", default=[], help="Selected CSV as LABEL=CSV_PATH. Repeatable.")
    parser.add_argument("--output-dir", required=True)
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    selected = [
        SelectedStage(label, path.resolve())
        for label, path in (_parse_labeled_path(value, "--selected") for value in args.selected)
    ]
    outputs = write_outputs(Path(args.reference_space).resolve(), selected, Path(args.output_dir).resolve())
    for key, path in outputs.items():
        print(f"{key}={path}")


if __name__ == "__main__":
    main()
