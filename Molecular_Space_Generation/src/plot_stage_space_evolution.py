from __future__ import annotations

import argparse
import math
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
from .io_utils import mkdir_path, path_exists, read_csv, resolve_io_path
from .space_data import resolve_smiles_space_file


STAGE_COLORS = [
    "#6B7280",
    "#2F6B9A",
    "#D97706",
    "#14866D",
    "#8B5CF6",
    "#B91C1C",
    "#0F766E",
    "#A16207",
    "#4F46E5",
    "#BE185D",
]


@dataclass(frozen=True)
class StageSpace:
    label: str
    space_dir: Path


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
            "font.size": 7.2,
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


def _load_projection(space: StageSpace) -> pd.DataFrame:
    config = make_default_config()
    config.space_dir = space.space_dir.resolve()
    projection = read_csv(resolve_smiles_space_file(config, "smiles_transformer_projection.csv")).copy()
    required = {"analysis_id", "smiles_canonical", "x", "y", "cluster_label"}
    missing = sorted(required - set(projection.columns))
    if missing:
        raise ValueError(f"{space.label} projection lacks required columns: {missing}")
    projection["stage_space"] = space.label
    projection["x"] = pd.to_numeric(projection["x"], errors="coerce")
    projection["y"] = pd.to_numeric(projection["y"], errors="coerce")
    projection["cluster_label"] = pd.to_numeric(projection["cluster_label"], errors="coerce").fillna(-1).astype(int)
    projection["smiles_canonical"] = projection["smiles_canonical"].astype(str)
    return projection.dropna(subset=["x", "y"])


def _load_selected_stage_smiles(selected: Iterable[SelectedStage]) -> Dict[str, str]:
    stage_by_smiles: Dict[str, str] = {}
    for item in selected:
        if not path_exists(item.csv_path):
            continue
        df = read_csv(item.csv_path)
        if "smiles_canonical" not in df.columns:
            continue
        if "rule_pass" in df.columns:
            df = df[df["rule_pass"].astype(str).str.lower().isin({"true", "1"})].copy()
        if "pubchem_status" in df.columns:
            df = df[df["pubchem_status"].astype(str) == "found"].copy()
        for smiles in df["smiles_canonical"].dropna().astype(str):
            stage_by_smiles.setdefault(smiles, item.label)
    return stage_by_smiles


def build_stage_points(spaces: List[StageSpace], selected: List[SelectedStage]) -> pd.DataFrame:
    stage_by_smiles = _load_selected_stage_smiles(selected)
    frames: List[pd.DataFrame] = []
    for space in spaces:
        projection = _load_projection(space)
        projection["molecule_stage"] = projection["smiles_canonical"].map(stage_by_smiles).fillna("basis")
        projection["is_generated_stage"] = projection["molecule_stage"] != "basis"
        frames.append(projection)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def build_cluster_centers(points: pd.DataFrame) -> pd.DataFrame:
    if points.empty:
        return pd.DataFrame()
    centers = (
        points[points["cluster_label"] >= 0]
        .groupby(["stage_space", "cluster_label"], as_index=False)
        .agg(
            center_x=("x", "mean"),
            center_y=("y", "mean"),
            n_molecules=("analysis_id", "count"),
            generated_fraction=("is_generated_stage", "mean"),
        )
    )
    return centers.sort_values(["stage_space", "cluster_label"]).reset_index(drop=True)


def build_center_drift(centers: pd.DataFrame, spaces: List[StageSpace]) -> pd.DataFrame:
    if centers.empty or len(spaces) < 2:
        return pd.DataFrame(columns=["from_stage", "to_stage", "cluster_label", "dx", "dy", "distance"])
    rows: List[dict] = []
    order = [space.label for space in spaces]
    for previous, current in zip(order[:-1], order[1:]):
        left = centers[centers["stage_space"] == previous]
        right = centers[centers["stage_space"] == current]
        merged = left.merge(right, on="cluster_label", how="inner", suffixes=("_from", "_to"))
        for row in merged.to_dict(orient="records"):
            dx = float(row["center_x_to"]) - float(row["center_x_from"])
            dy = float(row["center_y_to"]) - float(row["center_y_from"])
            rows.append(
                {
                    "from_stage": previous,
                    "to_stage": current,
                    "cluster_label": int(row["cluster_label"]),
                    "from_n_molecules": int(row["n_molecules_from"]),
                    "to_n_molecules": int(row["n_molecules_to"]),
                    "dx": dx,
                    "dy": dy,
                    "distance": math.sqrt(dx * dx + dy * dy),
                    "note": "diagnostic_only_separately_recomputed_umap",
                }
            )
    return pd.DataFrame(rows)


def _stage_color_map(points: pd.DataFrame, gray: bool) -> Dict[str, str]:
    stages = ["basis"] + sorted(stage for stage in points["molecule_stage"].dropna().unique() if stage != "basis")
    if gray:
        if len(stages) == 1:
            return {stages[0]: "#4B5563"}
        values = np.linspace(0.78, 0.18, len(stages))
        return {stage: str(value) for stage, value in zip(stages, values)}
    return {stage: STAGE_COLORS[idx % len(STAGE_COLORS)] for idx, stage in enumerate(stages)}


def _cluster_color(label: int) -> str:
    palette = plt.get_cmap("tab20")
    return palette(int(label) % 20)


def _plot_stage_panel(
    ax: plt.Axes,
    stage_points: pd.DataFrame,
    stage_centers: pd.DataFrame,
    stage_colors: Dict[str, str],
    *,
    gray: bool,
) -> None:
    noise = stage_points[stage_points["cluster_label"] < 0]
    if not noise.empty:
        ax.scatter(noise["x"], noise["y"], s=5, c="#D1D5DB", alpha=0.22, linewidths=0, rasterized=True)

    for molecule_stage, subset in stage_points[stage_points["cluster_label"] >= 0].groupby("molecule_stage"):
        alpha = 0.30 if molecule_stage == "basis" else 0.70
        size = 7 if molecule_stage == "basis" else 11
        ax.scatter(
            subset["x"],
            subset["y"],
            s=size,
            c=stage_colors.get(str(molecule_stage), "#6B7280"),
            alpha=alpha,
            linewidths=0,
            rasterized=True,
            label=str(molecule_stage),
        )

    for row in stage_centers.to_dict(orient="records"):
        label = int(row["cluster_label"])
        face = "#111827" if gray else _cluster_color(label)
        ax.scatter(
            row["center_x"],
            row["center_y"],
            s=58,
            marker="X",
            c=[face],
            edgecolors="white",
            linewidths=0.7,
            zorder=5,
        )
        ax.text(
            row["center_x"],
            row["center_y"],
            str(label),
            ha="center",
            va="center",
            fontsize=5.4,
            color="white",
            zorder=6,
        )

    ax.set_title(str(stage_points["stage_space"].iloc[0]))
    ax.set_xlabel("UMAP 1")
    ax.set_ylabel("UMAP 2")
    ax.tick_params(length=2.5, width=0.55)


def _plot_drift_panel(ax: plt.Axes, drift: pd.DataFrame, gray: bool) -> None:
    if drift.empty:
        ax.axis("off")
        ax.text(0.5, 0.5, "Cluster-center drift\nrequires >=2 spaces", ha="center", va="center")
        return
    drift = drift.copy().sort_values(["to_stage", "cluster_label"])
    transitions = list(drift["to_stage"].drop_duplicates())
    x_positions = {stage: idx for idx, stage in enumerate(transitions)}
    for cluster_label, subset in drift.groupby("cluster_label"):
        color = "#374151" if gray else _cluster_color(int(cluster_label))
        ax.plot(
            [x_positions[x] for x in subset["to_stage"]],
            subset["distance"],
            marker="o",
            markersize=3.5,
            linewidth=0.8,
            color=color,
            alpha=0.75,
        )
    ax.set_xticks(list(x_positions.values()), list(x_positions.keys()), rotation=25, ha="right")
    ax.set_ylabel("Center shift (a.u.)")
    ax.set_title("Diagnostic center shift")
    ax.tick_params(length=2.5, width=0.55)


def save_stage_evolution_figure(
    points: pd.DataFrame,
    centers: pd.DataFrame,
    drift: pd.DataFrame,
    spaces: List[StageSpace],
    output_prefix: Path,
    *,
    gray: bool = False,
    include_drift_panel: bool = True,
) -> None:
    _configure_matplotlib()
    n_stage_panels = len(spaces)
    n_panels = n_stage_panels + (1 if include_drift_panel and len(spaces) >= 2 else 0)
    ncols = min(3, n_panels)
    nrows = int(math.ceil(n_panels / ncols))
    fig_w = 3.45 * ncols
    fig_h = 3.05 * nrows
    fig, axes = plt.subplots(nrows, ncols, figsize=(fig_w, fig_h), constrained_layout=True)
    axes_arr = np.atleast_1d(axes).ravel()

    stage_colors = _stage_color_map(points, gray)
    for idx, space in enumerate(spaces):
        ax = axes_arr[idx]
        stage_points = points[points["stage_space"] == space.label]
        stage_centers = centers[centers["stage_space"] == space.label]
        _plot_stage_panel(ax, stage_points, stage_centers, stage_colors, gray=gray)

    next_idx = n_stage_panels
    if include_drift_panel and len(spaces) >= 2:
        _plot_drift_panel(axes_arr[next_idx], drift, gray=gray)
        next_idx += 1
    for ax in axes_arr[next_idx:]:
        ax.axis("off")

    handles: List[object] = []
    labels: List[str] = []
    for stage, color in stage_colors.items():
        handles.append(
            plt.Line2D(
                [0],
                [0],
                marker="o",
                color="none",
                markerfacecolor=color,
                markeredgewidth=0,
                markersize=5,
                alpha=0.85,
            )
        )
        labels.append(stage)
    handles.append(
        plt.Line2D(
            [0],
            [0],
            marker="X",
            color="none",
            markerfacecolor="#111827",
            markeredgecolor="white",
            markersize=6,
        )
    )
    labels.append("cluster center")
    fig.legend(handles, labels, loc="lower center", ncol=min(len(labels), 6), bbox_to_anchor=(0.5, -0.015))

    fig.savefig(resolve_io_path(output_prefix.with_suffix(".svg")), bbox_inches="tight")
    fig.savefig(resolve_io_path(output_prefix.with_suffix(".pdf")), bbox_inches="tight")
    fig.savefig(resolve_io_path(output_prefix.with_suffix(".png")), dpi=600, bbox_inches="tight")
    plt.close(fig)


def write_stage_evolution_outputs(
    spaces: List[StageSpace],
    selected: List[SelectedStage],
    output_dir: Path,
    *,
    style: str,
) -> Dict[str, Path]:
    mkdir_path(output_dir)
    points = build_stage_points(spaces, selected)
    centers = build_cluster_centers(points)
    drift = build_center_drift(centers, spaces)

    points_csv = output_dir / "stage_space_points.csv"
    centers_csv = output_dir / "stage_cluster_centers.csv"
    drift_csv = output_dir / "stage_cluster_center_drift.csv"
    points.to_csv(resolve_io_path(points_csv), index=False)
    centers.to_csv(resolve_io_path(centers_csv), index=False)
    drift.to_csv(resolve_io_path(drift_csv), index=False)

    outputs: Dict[str, Path] = {
        "points_csv": points_csv,
        "centers_csv": centers_csv,
        "drift_csv": drift_csv,
    }
    if style in {"color", "both"}:
        prefix = output_dir / "stage_space_evolution_color"
        save_stage_evolution_figure(points, centers, drift, spaces, prefix, gray=False)
        outputs["color_svg"] = prefix.with_suffix(".svg")
        outputs["color_pdf"] = prefix.with_suffix(".pdf")
        outputs["color_png"] = prefix.with_suffix(".png")
    if style in {"gray", "both"}:
        prefix = output_dir / "stage_space_evolution_gray"
        save_stage_evolution_figure(points, centers, drift, spaces, prefix, gray=True)
        outputs["gray_svg"] = prefix.with_suffix(".svg")
        outputs["gray_pdf"] = prefix.with_suffix(".pdf")
        outputs["gray_png"] = prefix.with_suffix(".png")
    return outputs


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Plot stage-wise SMILES Transformer UMAP evolution with stage-colored molecules "
            "and cluster-center markers."
        )
    )
    parser.add_argument("--space", action="append", required=True, help="Stage space as LABEL=SPACE_DIR. Repeatable.")
    parser.add_argument("--selected", action="append", default=[], help="Selected CSV as LABEL=CSV_PATH. Repeatable.")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--style", choices=["color", "gray", "both"], default="both")
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    spaces = [StageSpace(label, path.resolve()) for label, path in (_parse_labeled_path(v, "--space") for v in args.space)]
    selected = [
        SelectedStage(label, path.resolve())
        for label, path in (_parse_labeled_path(v, "--selected") for v in args.selected)
    ]
    outputs = write_stage_evolution_outputs(
        spaces=spaces,
        selected=selected,
        output_dir=Path(args.output_dir).resolve(),
        style=args.style,
    )
    for key, path in outputs.items():
        print(f"{key}={path}")


if __name__ == "__main__":
    main()
