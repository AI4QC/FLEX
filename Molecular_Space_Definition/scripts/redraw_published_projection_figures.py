"""Redraw published molecular-space projection figures from saved CSV outputs."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
SPACE_DIR = ROOT / "outputs" / "space_analysis"

FIGURE_SPECS = [
    {
        "title": "ECFP Molecular Space Projection",
        "csv": SPACE_DIR / "ECFP" / "morgan_radius2_2048bits" / "data" / "ecfp_projection.csv",
        "out": SPACE_DIR / "ECFP" / "morgan_radius2_2048bits" / "figures" / "morgan_radius2_2048bits_projection.png",
    },
    {
        "title": "GROVER Molecular Space Projection",
        "csv": SPACE_DIR / "GNN" / "pretrained_grover_graph" / "data" / "gnn_projection.csv",
        "out": SPACE_DIR / "GNN" / "pretrained_grover_graph" / "figures" / "pretrained_grover_graph_projection.png",
    },
    {
        "title": "MHG-GED Molecular Space Projection",
        "csv": SPACE_DIR / "GNN" / "pretrained_mhg_ged_graph" / "data" / "gnn_projection.csv",
        "out": SPACE_DIR / "GNN" / "pretrained_mhg_ged_graph" / "figures" / "pretrained_mhg_ged_graph_projection.png",
    },
    {
        "title": "ChemBERTa Molecular Space Projection",
        "csv": SPACE_DIR / "Smiles_LLM" / "chemberta_cls_pooling" / "data" / "smiles_lm_projection.csv",
        "out": SPACE_DIR / "Smiles_LLM" / "chemberta_cls_pooling" / "figures" / "chemberta_cls_pooling_projection.png",
    },
    {
        "title": "SMILES Transformer Molecular Space Projection",
        "csv": SPACE_DIR / "Smiles_LLM" / "smiles_transformer_pretrained" / "data" / "smiles_transformer_projection.csv",
        "out": SPACE_DIR / "Smiles_LLM" / "smiles_transformer_pretrained" / "figures" / "smiles_transformer_pretrained_projection.png",
    },
    {
        "title": "ECFP Molecular Space Projection",
        "csv": SPACE_DIR / "selected_best_methods" / "data" / "ecfp" / "ecfp_projection.csv",
        "out": SPACE_DIR / "selected_best_methods" / "figures" / "ecfp_projection.png",
    },
    {
        "title": "GROVER Molecular Space Projection",
        "csv": SPACE_DIR / "selected_best_methods" / "data" / "gnn_grover" / "gnn_projection.csv",
        "out": SPACE_DIR / "selected_best_methods" / "figures" / "gnn_grover_projection.png",
    },
    {
        "title": "SMILES Transformer Molecular Space Projection",
        "csv": SPACE_DIR / "Smiles_LLM" / "smiles_transformer_pretrained" / "data" / "smiles_transformer_projection.csv",
        "out": SPACE_DIR / "selected_best_methods" / "figures" / "smiles_transformer_pretrained_projection.png",
    },
]


def _save_path(path: Path) -> str:
    resolved = path.resolve()
    if os.name == "nt":
        return "\\\\?\\" + str(resolved)
    return str(resolved)


plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": 9.5,
        "axes.labelsize": 10.5,
        "axes.titlesize": 12.5,
        "xtick.labelsize": 8.8,
        "ytick.labelsize": 8.8,
        "axes.linewidth": 0.8,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    }
)


def _cluster_values(df: pd.DataFrame) -> list[int]:
    return sorted(int(value) for value in df["cluster_label"].dropna().unique())


def _plot_stage(
    ax,
    df: pd.DataFrame,
    mask,
    color,
    *,
    label: str | None,
    marker: str = "o",
    edgecolor: str = "white",
    linewidth: float = 0.35,
    alpha: float = 0.84,
    size: float = 32,
):
    if not mask.any():
        return
    ax.scatter(
        df.loc[mask, "x"],
        df.loc[mask, "y"],
        s=size,
        c=[color],
        marker=marker,
        alpha=alpha,
        label=label,
        edgecolors=edgecolor,
        linewidths=linewidth,
        rasterized=True,
    )


def draw_projection(csv_path: Path, output_path: Path, title: str) -> None:
    df = pd.read_csv(csv_path)
    clusters = _cluster_values(df)
    palette = plt.get_cmap("tab20", max(1, len(clusters)))
    colors = {cluster: palette(i % palette.N) for i, cluster in enumerate(clusters)}
    colors[-1] = (0.45, 0.47, 0.50, 0.78)

    fig, ax = plt.subplots(figsize=(8.0, 6.8), constrained_layout=True)

    for cluster in clusters:
        cluster_mask = df["cluster_label"].astype(int) == cluster
        if cluster == -1:
            _plot_stage(
                ax,
                df,
                cluster_mask,
                colors[-1],
                label="noise",
                edgecolor="none",
                alpha=0.60,
                size=28,
            )
            continue

        stage = df["cluster_assignment_stage"].fillna("")
        core_mask = cluster_mask & (stage == "core")
        border_mask = cluster_mask & (stage == "border_reassigned")
        fallback_mask = cluster_mask & (stage == "fallback_clustered")

        _plot_stage(ax, df, core_mask, colors[cluster], label=f"cluster {cluster}")
        _plot_stage(
            ax,
            df,
            border_mask,
            colors[cluster],
            label=None,
            edgecolor="#222222",
            linewidth=0.45,
            alpha=0.90,
            size=38,
        )
        _plot_stage(
            ax,
            df,
            fallback_mask,
            colors[cluster],
            label=f"cluster {cluster}" if not core_mask.any() else None,
            marker="s",
            alpha=0.82,
            size=34,
        )

    for _, row in df.nlargest(min(8, len(df)), "doi_count").iterrows():
        ax.annotate(
            row["analysis_id"],
            (float(row["x"]), float(row["y"])),
            fontsize=7.6,
            alpha=0.82,
            fontweight="bold",
        )

    ax.set_title(title, loc="left", fontweight="bold", pad=8)
    ax.set_xlabel("Component 1")
    ax.set_ylabel("Component 2")
    ax.grid(color="#D7DCE2", linewidth=0.6, alpha=0.72)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    if len(clusters) <= 12:
        ax.legend(fontsize=8.5, title="Clusters", title_fontsize=9.5, frameon=True, framealpha=0.92)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(_save_path(output_path), dpi=320, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main(specs: Iterable[dict[str, Path | str]] = FIGURE_SPECS) -> None:
    for spec in specs:
        draw_projection(Path(spec["csv"]), Path(spec["out"]), str(spec["title"]))
        print(f"Saved {spec['out']}")


if __name__ == "__main__":
    main()
