"""Build a focused first-review package with three advisor-facing figures."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
from rdkit import Chem
from rdkit.Chem import Draw

from LLM_Virtual_Screening.scripts.build_teacher_review_package import read_score_exports, rounded_export, summarize_scores
from LLM_Virtual_Screening.scripts.review_figure_utils import MODEL_DISPLAY, find_font, repo_root_from_script


def setup_output(output_dir: Path) -> tuple[Path, Path]:
    assets = output_dir / "assets"
    tables = output_dir / "tables"
    assets.mkdir(parents=True, exist_ok=True)
    tables.mkdir(parents=True, exist_ok=True)
    return assets, tables


def wrap_text(text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    dummy = Image.new("RGB", (10, 10))
    draw = ImageDraw.Draw(dummy)
    for word in words:
        trial = word if not current else f"{current} {word}"
        width = draw.textbbox((0, 0), trial, font=font)[2]
        if width <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def build_scored_tables(args: argparse.Namespace) -> dict[str, pd.DataFrame]:
    long_df, _qc = read_score_exports(args.score_dir)
    blind_packet = pd.read_csv(args.review_dir / "blind_packet_draft.csv")
    score_tables = summarize_scores(long_df, blind_packet)
    molecule_scores = score_tables["molecule_summary"].copy()

    packet = blind_packet[["blind_id", "smiles", "formula", "structural_family"]].copy()
    private_map = pd.read_csv(args.review_dir / "private_map.csv")
    membership = pd.read_csv(args.review_dir / "model_membership_map.csv")
    projection = pd.read_csv(args.projection_csv)

    scored = molecule_scores.merge(packet, on=["blind_id", "formula", "structural_family"], how="left")
    scored = scored.merge(
        private_map[["blind_id", "analysis_id", "selected_by_models", "model_count_in_topn"]],
        on="blind_id",
        how="left",
    )
    scored = scored.merge(
        projection[["analysis_id", "x", "y", "cluster_label", "cluster_confidence", "electrolyte_family"]],
        on="analysis_id",
        how="left",
    )
    scored = scored.sort_values(
        ["practical_score", "consensus_score", "keep_rate", "score_sd"],
        ascending=[False, False, False, True],
    ).reset_index(drop=True)
    scored["rank_focus"] = np.arange(1, len(scored) + 1)
    top10 = scored.head(10).copy()

    model_rows = membership.merge(
        molecule_scores[
            [
                "blind_id",
                "practical_score",
                "consensus_score",
                "mean_overall",
                "mean_synthesis",
                "mean_safety",
                "keep_rate",
                "score_sd",
            ]
        ],
        on="blind_id",
        how="left",
    )
    model_rows["model_display"] = model_rows["model_tag"].map(MODEL_DISPLAY).fillna(model_rows["model_tag"])
    model_summary = (
        model_rows.groupby(["model_tag", "model_display"])
        .agg(
            rows=("blind_id", "count"),
            unique_blind_ids=("blind_id", "nunique"),
            mean_practical_score=("practical_score", "mean"),
            median_practical_score=("practical_score", "median"),
            sd_practical_score=("practical_score", lambda x: x.std(ddof=0)),
            mean_overall=("mean_overall", "mean"),
            mean_synthesis=("mean_synthesis", "mean"),
            mean_keep_rate=("keep_rate", "mean"),
        )
        .reset_index()
    )
    model_summary = model_summary.sort_values("mean_practical_score", ascending=False).reset_index(drop=True)
    model_summary["rank_after_review"] = np.arange(1, len(model_summary) + 1)

    return {
        "scored": scored,
        "top10": top10,
        "projection": projection,
        "model_rows": model_rows,
        "model_summary": model_summary,
    }


def draw_top10_structures(top10: pd.DataFrame, out_png: Path) -> None:
    cols = 5
    rows = 2
    cell_w = 430
    cell_h = 365
    mol_h = 245
    pad = 18
    canvas = Image.new("RGB", (cols * cell_w, rows * cell_h), "white")
    draw = ImageDraw.Draw(canvas)
    title_font = find_font(22, bold=True)
    meta_font = find_font(17)
    small_font = find_font(15)

    for idx, row in top10.reset_index(drop=True).iterrows():
        r = idx // cols
        c = idx % cols
        x0 = c * cell_w
        y0 = r * cell_h
        draw.rounded_rectangle(
            [x0 + 8, y0 + 8, x0 + cell_w - 8, y0 + cell_h - 8],
            radius=10,
            outline=(205, 213, 219),
            width=2,
            fill=(252, 253, 254),
        )
        mol = Chem.MolFromSmiles(str(row["smiles"]))
        if mol is not None:
            mol_img = Draw.MolToImage(mol, size=(cell_w - 2 * pad, mol_h), fitImage=True)
            canvas.paste(mol_img.convert("RGB"), (x0 + pad, y0 + pad))
        else:
            draw.text((x0 + pad, y0 + pad + 90), "Invalid SMILES", fill=(160, 40, 40), font=title_font)

        label = f"#{int(row['rank_focus'])}  {row['blind_id']}  score {row['practical_score']:.2f}"
        draw.text((x0 + pad, y0 + mol_h + 24), label, fill=(24, 45, 58), font=title_font)
        meta = f"{row['structural_family']} | {row['formula']}"
        draw.text((x0 + pad, y0 + mol_h + 55), meta, fill=(57, 76, 91), font=meta_font)
        desc = f"overall {row['mean_overall']:.2f}, synthesis/purchase {row['mean_synthesis']:.2f}, keep {int(row['keep_count'])}/{int(row['reviewer_count'])}"
        for line_idx, line in enumerate(wrap_text(desc, small_font, cell_w - 2 * pad)):
            draw.text((x0 + pad, y0 + mol_h + 83 + 20 * line_idx), line, fill=(80, 94, 105), font=small_font)

    canvas.save(out_png)


def plot_space_map(projection: pd.DataFrame, top10: pd.DataFrame, out_png: Path) -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
        }
    )
    fig = plt.figure(figsize=(8.2, 4.8), dpi=300)
    gs = fig.add_gridspec(1, 2, width_ratios=[3.3, 1.35], wspace=0.08)
    ax = fig.add_subplot(gs[0, 0])
    ax_tbl = fig.add_subplot(gs[0, 1])
    ax.scatter(projection["x"], projection["y"], s=2.0, c="#c9d0d6", alpha=0.22, linewidths=0)

    colors = plt.cm.viridis(np.linspace(0.08, 0.88, len(top10)))
    ax.scatter(top10["x"], top10["y"], s=105, facecolors="none", edgecolors=colors, linewidths=2.0, zorder=5)
    ax.scatter(top10["x"], top10["y"], s=18, c=colors, edgecolors="white", linewidths=0.45, zorder=6)
    ax.set_title("Top-scored molecules in the final expanded ST space", loc="left", fontsize=10, weight="bold")
    ax.set_xlabel("SMILES Transformer UMAP-1")
    ax.set_ylabel("SMILES Transformer UMAP-2")
    ax.grid(False)

    ax_tbl.axis("off")
    ax_tbl.text(0.0, 1.0, "Ranked high-score IDs", transform=ax_tbl.transAxes, fontsize=9, weight="bold", va="top")
    y = 0.91
    for _, row in top10.iterrows():
        line = f"#{int(row['rank_focus'])} {row['blind_id']} | {row['structural_family']} | {row['practical_score']:.2f}"
        ax_tbl.text(0.0, y, line, transform=ax_tbl.transAxes, fontsize=7.2, va="top")
        y -= 0.075
    ax_tbl.text(
        0.0,
        0.06,
        "Grey: 24,327 expanded-space molecules\nColored markers: current top 10",
        transform=ax_tbl.transAxes,
        fontsize=7,
        color="#566573",
        va="bottom",
    )
    fig.savefig(out_png, bbox_inches="tight")
    plt.close(fig)


def plot_model_scores(model_rows: pd.DataFrame, model_summary: pd.DataFrame, out_png: Path) -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
        }
    )
    order = model_summary["model_tag"].tolist()
    display = model_summary.set_index("model_tag").loc[order, "model_display"].tolist()
    palette = {
        "claude": "#4c78a8",
        "gemini": "#72b7b2",
        "gpt": "#54a24b",
        "minimax": "#b279a2",
        "qwen": "#f2a541",
    }
    fig, ax = plt.subplots(figsize=(6.2, 3.8), dpi=300)
    means = model_summary.set_index("model_tag").loc[order, "mean_practical_score"].to_numpy()
    sds = model_summary.set_index("model_tag").loc[order, "sd_practical_score"].to_numpy()
    x = np.arange(len(order))
    ax.bar(x, means, yerr=sds, capsize=3, color=[palette.get(m, "#888888") for m in order], alpha=0.86, width=0.58)

    rng = np.random.default_rng(20260703)
    for i, model in enumerate(order):
        vals = model_rows.loc[model_rows["model_tag"] == model, "practical_score"].dropna().to_numpy()
        jitter = rng.normal(0, 0.045, size=len(vals))
        ax.scatter(np.full(len(vals), i) + jitter, vals, s=12, c="white", edgecolors="#2f3e46", linewidths=0.45, zorder=4)
    ax.set_xticks(x, display)
    ax.set_ylim(2.45, 4.35)
    ax.set_ylabel("Expert practical score (1-5)")
    ax.set_title("Expert scores of the five model-selected shortlists", loc="left", fontsize=10, weight="bold")
    ax.axhline(model_rows["practical_score"].mean(), color="#7f8c8d", linestyle="--", linewidth=0.8)
    for i, mean in enumerate(means):
        ax.text(i, mean - 0.06, f"{mean:.2f}", ha="center", va="top", fontsize=8, weight="bold", color="white")
    fig.text(0.98, 0.02, "Bars: mean +/- SD; dots: model-row molecules (n=20 each)", ha="right", va="bottom", fontsize=7, color="#566573")
    fig.subplots_adjust(bottom=0.18)
    fig.savefig(out_png, bbox_inches="tight")
    plt.close(fig)


def markdown_table(df: pd.DataFrame) -> str:
    if df.empty:
        return "_No rows._"
    headers = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for _, row in df.iterrows():
        values = []
        for col in df.columns:
            value = row[col]
            if isinstance(value, float):
                values.append(f"{value:.3f}".rstrip("0").rstrip("."))
            else:
                values.append(str(value))
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def write_report(output_dir: Path, tables: dict[str, pd.DataFrame]) -> None:
    top10 = tables["top10"]
    model_summary = tables["model_summary"].copy()
    model_table = model_summary[
        ["rank_after_review", "model_display", "mean_practical_score", "median_practical_score", "mean_overall", "mean_synthesis", "mean_keep_rate"]
    ].copy()
    for col in ["mean_practical_score", "median_practical_score", "mean_overall", "mean_synthesis", "mean_keep_rate"]:
        model_table[col] = model_table[col].map(lambda x: f"{x:.2f}")
    top_table = top10[["rank_focus", "blind_id", "structural_family", "formula", "practical_score", "consensus_score", "mean_overall", "mean_synthesis", "keep_count"]].copy()
    for col in ["practical_score", "consensus_score", "mean_overall", "mean_synthesis"]:
        top_table[col] = top_table[col].map(lambda x: f"{x:.2f}")
    lines = [
        "# From space expansion to the first blinded review: briefing",
        "",
        "## Scope",
        "",
        "This briefing covers only the main line of results between the end of the molecular-space expansion and the close of first-round blinded scoring. To keep it quick to review, it keeps three figures: the structures of the highest-scoring molecules, where they sit in the space, and a comparison of the five models after the blinded review.",
        "",
        "## Approach",
        "",
        "1. The expansion is complete: 23,505 generated molecules plus 822 seeds make up the final expanded space of 24,327.",
        "2. The generated molecules went through AutoDFT's opt/SP/ESP calculations and property extraction; 21,131 of them carry complete DFT labels and can be used for LLM candidate cards.",
        "3. The frozen v006 prompt was used for all five model labels. Every model saw the same 100-card batches under the same fixed random seed, and 1,060/1,060 model-batch outputs passed structured validation.",
        "4. Validated nominations were aggregated per model, and each model's top200 went into the commercial-availability pre-screen.",
        "5. The commercial-availability weight is kept conservative at 0.10. The final blind draft holds 100 per-model records, which deduplicate to 75 blind IDs.",
        "6. The five first-round scoring CSVs are aggregated by blind ID with equal weight. The model comparison below is a benchmark produced by reconnecting model provenance *after* the scores were locked.",
        "",
        "### Figure 1. The 10 molecules with the highest combined blinded score",
        "",
        "![Top 10 structures](assets/fig_top10_structures.png)",
        "",
        markdown_table(top_table),
        "",
        "### Figure 2. Where the high-scoring molecules sit in the expanded space",
        "",
        "![Top 10 positions in final space](assets/fig_space_map.png)",
        "",
        "### Figure 3. The five models compared after the first blinded review",
        "",
        "![Model expert score comparison](assets/fig_model_scores.png)",
        "",
        markdown_table(model_table),
        "",
        "## Scoring and quality control",
        "",
        "- The combined practical score is not a plain average. The current weights are: structure reasonableness 0.05, additive suitability 0.20, interface potential 0.20, safety 0.10, synthesis/purchase feasibility 0.20, overall priority 0.25.",
        "- The five score sets are weighted equally; no per-reviewer weighting is applied.",
        "- All five cover the 75 blind IDs. Under the locking rule a blank score counts as the minimum of 1 and a blank decision counts as uncertain, so this aggregation has no missing or invalid entries.",
        "- Figures 1 and 2 show blind IDs only. Figure 3 is the post-review benchmark and therefore names the five models.",
        "",
    ]
    (output_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")


def build(args: argparse.Namespace) -> None:
    assets, table_dir = setup_output(args.output_dir)
    tables = build_scored_tables(args)
    top10 = tables["top10"]

    rounded_export(top10[["rank_focus", "blind_id", "smiles", "formula", "structural_family", "practical_score", "consensus_score", "mean_overall", "mean_synthesis", "keep_count", "x", "y", "cluster_label"]], table_dir / "top10.csv")
    rounded_export(tables["model_summary"], table_dir / "model_scores.csv")
    rounded_export(tables["model_rows"][["model_tag", "model_display", "blind_id", "practical_score", "consensus_score", "mean_overall", "mean_synthesis", "keep_rate"]], table_dir / "model_score_rows.csv")

    draw_top10_structures(top10, assets / "fig_top10_structures.png")
    plot_space_map(tables["projection"], top10, assets / "fig_space_map.png")
    plot_model_scores(tables["model_rows"], tables["model_summary"], assets / "fig_model_scores.png")
    write_report(args.output_dir, tables)

    manifest = {
        "output_dir": str(args.output_dir),
        "figures": [
            "assets/fig_top10_structures.png",
            "assets/fig_space_map.png",
            "assets/fig_model_scores.png",
        ],
        "top10_rows": int(top10.shape[0]),
        "model_rows": int(tables["model_rows"].shape[0]),
        "model_summary_rows": int(tables["model_summary"].shape[0]),
        "projection_rows": int(tables["projection"].shape[0]),
        "note": "Model comparison intentionally unblinds model tags after expert scoring.",
    }
    (args.output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def main() -> None:
    repo = repo_root_from_script()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--score-dir", type=Path, default=repo / "LLM_Virtual_Screening" / "scores")
    parser.add_argument(
        "--review-dir",
        type=Path,
        default=repo / "LLM_Virtual_Screening" / "reports" / "review" / "li_v6_weighted_review_r1",
    )
    parser.add_argument(
        "--projection-csv",
        type=Path,
        default=repo
        / "Molecular_Space_Definition"
        / "outputs"
        / "space_analysis"
        / "stage_10_expanded_24327"
        / "data"
        / "st"
        / "smiles_transformer_projection.csv",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=repo / "LLM_Virtual_Screening" / "reports" / "teacher_review" / "route_focus_20260703",
    )
    args = parser.parse_args()
    build(args)


if __name__ == "__main__":
    main()
