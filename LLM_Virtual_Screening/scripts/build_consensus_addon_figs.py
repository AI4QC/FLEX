"""Build add-on figures for the teacher-review consensus report."""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from PIL import Image, ImageDraw
from rdkit import Chem
from rdkit.Chem import Draw

from LLM_Virtual_Screening.scripts.review_figure_utils import find_font, repo_root_from_script


MODEL_SHORT = {
    "Claude": "Cl",
    "Gemini": "Ge",
    "GPT": "GPT",
    "MiniMax": "MM",
    "Qwen": "Qw",
}


def short_models(display_models: str) -> str:
    out = display_models
    for full, short in MODEL_SHORT.items():
        out = out.replace(full, short)
    return out.replace(" + ", "+")


def draw_top20_ge3_structures(rows: pd.DataFrame, out_png: Path) -> None:
    rows = rows.sort_values(
        ["model_count", "practical_score", "candidate_id"],
        ascending=[False, False, True],
    ).reset_index(drop=True)
    cols = 4
    cell_w = 430
    cell_h = 355
    mol_h = 210
    pad = 16
    n_rows = (len(rows) + cols - 1) // cols
    canvas = Image.new("RGB", (cols * cell_w, n_rows * cell_h), "white")
    draw = ImageDraw.Draw(canvas)
    title_font = find_font(20, bold=True)
    meta_font = find_font(15)
    small_font = find_font(13)

    for idx, row in rows.iterrows():
        grid_r = idx // cols
        grid_c = idx % cols
        x0 = grid_c * cell_w
        y0 = grid_r * cell_h
        draw.rounded_rectangle(
            [x0 + 8, y0 + 8, x0 + cell_w - 8, y0 + cell_h - 8],
            radius=8,
            outline=(205, 213, 219),
            width=2,
            fill=(252, 253, 254),
        )
        mol = Chem.MolFromSmiles(str(row["smiles"]))
        if mol is not None:
            mol_img = Draw.MolToImage(mol, size=(cell_w - 2 * pad, mol_h), fitImage=True)
            canvas.paste(mol_img.convert("RGB"), (x0 + pad, y0 + pad))

        model_count = int(float(row["model_count"]))
        keep = int(float(row["keep_count"])) if pd.notna(row["keep_count"]) else 0
        score = float(row["practical_score"]) if pd.notna(row["practical_score"]) else float("nan")
        header = f"{row['blind_id']} | {row['candidate_id']} | {model_count}/5"
        draw.text((x0 + pad, y0 + mol_h + 24), header, fill=(24, 45, 58), font=title_font)
        meta = f"{row['family']} | {row['formula']} | expert {score:.2f} | keep {keep}/4"
        draw.text((x0 + pad, y0 + mol_h + 53), meta, fill=(57, 76, 91), font=meta_font)
        cas = row["cas_numbers"] if pd.notna(row["cas_numbers"]) and str(row["cas_numbers"]).strip() else "CAS pending"
        draw.text((x0 + pad, y0 + mol_h + 78), f"CAS {cas}", fill=(80, 94, 105), font=small_font)
        models = short_models(str(row["display_models"]))
        for line_i, line in enumerate(textwrap.wrap(models, width=44)[:2]):
            draw.text((x0 + pad, y0 + mol_h + 100 + 18 * line_i), line, fill=(80, 94, 105), font=small_font)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_png)


def load_data(root: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    report_dir = root / "LLM_Virtual_Screening" / "reports" / "teacher_review" / "consensus_20260703"
    top20 = pd.read_csv(report_dir / "tables" / "top20_ge3.csv")
    top10 = pd.read_csv(
        root
        / "LLM_Virtual_Screening"
        / "reports"
        / "teacher_review"
        / "route_focus_20260703"
        / "tables"
        / "top10.csv"
    )
    private_map = pd.read_csv(
        root
        / "LLM_Virtual_Screening"
        / "reports"
        / "review"
        / "li_v6_weighted_review_r1"
        / "private_map.csv"
    )[["blind_id", "candidate_id"]]
    top10 = top10.merge(private_map, on="blind_id", how="left")
    pool = pd.read_csv(
        root / "LLM_Virtual_Screening" / "data" / "candidate_pool" / "candidate_cards_v004.csv",
        usecols=[
            "candidate_id",
            "x",
            "y",
            "cluster_label",
            "dft_dataset_status",
            "dft_generated_pool_index",
        ],
    )
    combined_space = pool.copy()
    top20 = top20.merge(
        pool[["candidate_id", "x", "y", "cluster_label"]],
        on="candidate_id",
        how="left",
        suffixes=("", "_pool"),
    )
    return top20, top10, combined_space


def plot_space_compare(top20: pd.DataFrame, top10: pd.DataFrame, background: pd.DataFrame, out_base: Path) -> None:
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = ["Arial", "DejaVu Sans", "Liberation Sans"]
    plt.rcParams["svg.fonttype"] = "none"
    plt.rcParams["pdf.fonttype"] = 42
    plt.rcParams["font.size"] = 8
    plt.rcParams["axes.linewidth"] = 0.7
    plt.rcParams["axes.spines.right"] = False
    plt.rcParams["axes.spines.top"] = False

    consensus_ids = set(top20["candidate_id"])
    expert_ids = set(top10["candidate_id"])
    overlap = consensus_ids & expert_ids
    top20_only = top20.loc[~top20["candidate_id"].isin(overlap)].copy()
    top10_only = top10.loc[~top10["candidate_id"].isin(overlap)].copy()
    overlap_rows = top20.loc[top20["candidate_id"].isin(overlap)].copy()

    fig = plt.figure(figsize=(10.5, 6.3), dpi=300)
    gs = fig.add_gridspec(2, 2, width_ratios=[1.45, 1.0], height_ratios=[1, 1], wspace=0.24, hspace=0.30)
    ax_full = fig.add_subplot(gs[:, 0])
    ax_c6 = fig.add_subplot(gs[0, 1])
    ax_y10 = fig.add_subplot(gs[1, 1])

    bg_color = "#C8D0D8"
    consensus_color = "#1F77B4"
    expert_color = "#E69F00"
    overlap_color = "#C44E52"

    def draw_points(ax, label_mode: bool = False) -> None:
        ax.scatter(background["x"], background["y"], s=3, c=bg_color, alpha=0.23, linewidths=0, label="24,327 combined candidate-card molecules")
        ax.scatter(
            top20_only["x"],
            top20_only["y"],
            s=52,
            c=consensus_color,
            edgecolor="white",
            linewidth=0.7,
            label="top20 >=3-model consensus",
            zorder=4,
        )
        ax.scatter(
            top10_only["x"],
            top10_only["y"],
            s=58,
            marker="s",
            c=expert_color,
            edgecolor="white",
            linewidth=0.7,
            label="expert-score top10",
            zorder=5,
        )
        if not overlap_rows.empty:
            ax.scatter(
                overlap_rows["x"],
                overlap_rows["y"],
                s=105,
                marker="*",
                c=overlap_color,
                edgecolor="white",
                linewidth=0.7,
                label="same candidate",
                zorder=6,
            )
        if label_mode:
            consensus_offsets = {
                "B068": (-22, 10),
                "B002": (10, 8),
                "B026": (-22, -15),
                "B067": (8, 8),
            }
            expert_offsets = {
                "B031": (8, -18),
                "B013": (-20, -16),
                "B052": (8, -18),
                "B034": (6, -14),
                "B060": (-8, -16),
            }
            for _, row in top20.iterrows():
                offset = consensus_offsets.get(str(row["blind_id"]), (4, 4))
                ax.annotate(
                    str(row["blind_id"]),
                    (row["x"], row["y"]),
                    xytext=offset,
                    textcoords="offset points",
                    color=consensus_color,
                    fontsize=7,
                    weight="bold",
                    bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.72),
                    zorder=7,
                )
            for _, row in top10.iterrows():
                offset = expert_offsets.get(str(row["blind_id"]), (-4, -9))
                ax.annotate(
                    f"{row['blind_id']}*",
                    (row["x"], row["y"]),
                    xytext=offset,
                    textcoords="offset points",
                    color="#8A5A00",
                    fontsize=7,
                    weight="bold",
                    bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.72),
                    zorder=7,
                )

    draw_points(ax_full, label_mode=False)
    ax_full.set_title("Combined candidate-card chemical space", loc="left", fontsize=10, weight="bold")
    ax_full.set_xlabel("SMILES Transformer UMAP-1")
    ax_full.set_ylabel("SMILES Transformer UMAP-2")
    ax_full.legend(loc="lower right", fontsize=7, frameon=False, markerscale=0.9)
    ax_full.text(
        0.02,
        0.98,
        "No exact candidate overlap with expert top10" if not overlap else f"{len(overlap)} exact overlaps with expert top10",
        transform=ax_full.transAxes,
        ha="left",
        va="top",
        fontsize=7.5,
        color="#35495E",
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#D5DEE8", alpha=0.86),
    )

    draw_points(ax_c6, label_mode=True)
    ax_c6.set_title("Zoom: carbonate/ester cluster around y≈3", loc="left", fontsize=9, weight="bold")
    ax_c6.set_xlim(-2.0, 0.8)
    ax_c6.set_ylim(2.25, 4.15)
    ax_c6.set_xlabel("UMAP-1")
    ax_c6.set_ylabel("UMAP-2")
    ax_c6.text(
        0.02,
        0.96,
        "5/7 consensus molecules fall near expert B031/B013/B052",
        transform=ax_c6.transAxes,
        ha="left",
        va="top",
        fontsize=7,
        color="#35495E",
        bbox=dict(boxstyle="round,pad=0.20", fc="white", ec="none", alpha=0.78),
    )

    draw_points(ax_y10, label_mode=True)
    ax_y10.set_title("Zoom: y≈10 neighborhood", loc="left", fontsize=9, weight="bold")
    ax_y10.set_xlim(-0.5, 2.7)
    ax_y10.set_ylim(8.8, 10.7)
    ax_y10.set_xlabel("UMAP-1")
    ax_y10.set_ylabel("UMAP-2")
    ax_y10.text(
        0.02,
        0.04,
        "2/7 consensus molecules are close to expert B034/B060",
        transform=ax_y10.transAxes,
        ha="left",
        va="bottom",
        fontsize=7,
        color="#35495E",
    )

    for ax in [ax_full, ax_c6, ax_y10]:
        ax.tick_params(labelsize=7, width=0.7, length=3)

    out_base.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_base.with_suffix(".png"), dpi=300, bbox_inches="tight")
    fig.savefig(out_base.with_suffix(".svg"), bbox_inches="tight")
    plt.close(fig)


def update_report(report_path: Path) -> None:
    text = report_path.read_text(encoding="utf-8")
    structure_block = (
        "\n## top20 至少三模型共识分子结构\n\n"
        "下图汇总当前每个模型 top20 中至少 3 个模型共同命中的 7 个分子。"
        "标签中保留盲审 ID、候选 ID、命中模型数、类别、分子式、专家实用分、保留票和 CAS。\n\n"
        "![top20至少三模型共识分子结构](assets/top20_ge3_struct.png)\n"
    )
    space_block = (
        "\n## 共识分子与专家 Top10 的化学空间位置对比\n\n"
        "空间图以 24,327 个合并候选卡分子为背景，保持和前序化学空间映射图一致。蓝色圆点为 top20 至少三模型共识分子，"
        "橙色方块为专家评分 Top10。当前 7 个共识分子与专家 Top10 没有完全相同的候选 ID；"
        "但其中 5 个位于低 y 的 carbonate/ester 区域，接近专家 Top10 中的 B031、B013 和 B052；"
        "另有 2 个位于 y≈10 附近，接近专家 Top10 中的 B034 和 B060。专家 Top10 在右侧高 x 区域的 nitrile/sulfone 分子，"
        "当前 top20 三票共识未覆盖。\n\n"
        "![共识分子与专家Top10化学空间对比](assets/top20_ge3_space.png)\n"
    )

    if "![top20至少三模型共识分子结构]" not in text:
        anchor = "## 扩宽 topN 后的交集数量变化"
        text = text.replace(anchor, structure_block + "\n" + anchor)
    if "![共识分子与专家Top10化学空间对比]" not in text:
        anchor = "## 与专家评分结果的对应关系"
        text = text.replace(anchor, space_block + "\n" + anchor)
    report_path.write_text(text, encoding="utf-8")


def main() -> None:
    root = repo_root_from_script()
    report_dir = root / "LLM_Virtual_Screening" / "reports" / "teacher_review" / "consensus_20260703"
    assets_dir = report_dir / "assets"
    table_dir = report_dir / "tables"
    top20, top10, background = load_data(root)
    draw_top20_ge3_structures(top20, assets_dir / "top20_ge3_struct.png")
    plot_space_compare(top20, top10, background, assets_dir / "top20_ge3_space")

    top20_out = top20.copy()
    top20_out["source_group"] = "top20_ge3_consensus"
    top10_out = top10.copy()
    top10_out["source_group"] = "expert_top10"
    shared_cols = ["source_group", "blind_id", "candidate_id", "x", "y", "cluster_label"]
    source = pd.concat(
        [
            top20_out.reindex(columns=shared_cols + ["model_count", "display_models", "practical_score", "keep_count"]),
            top10_out.rename(columns={"rank_focus": "expert_rank"}).reindex(
                columns=shared_cols + ["expert_rank", "practical_score", "keep_count", "structural_family"]
            ),
        ],
        ignore_index=True,
    )
    source.to_csv(table_dir / "space_compare.csv", index=False)
    update_report(report_dir / "report.md")

    manifest_path = report_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest.setdefault("outputs", {}).update(
        {
            "top20_ge3_structures": "assets/top20_ge3_struct.png",
            "top20_ge3_space_png": "assets/top20_ge3_space.png",
            "top20_ge3_space_svg": "assets/top20_ge3_space.svg",
            "space_compare": "tables/space_compare.csv",
        }
    )
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
