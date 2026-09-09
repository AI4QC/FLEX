"""Build model-consensus intersection analysis for the Li v006 review pool."""

from __future__ import annotations

import argparse
import json
import shutil
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw
from rdkit import Chem
from rdkit.Chem import Draw

from LLM_Virtual_Screening.scripts.build_teacher_review_package import read_score_exports, rounded_export, summarize_scores
from LLM_Virtual_Screening.scripts.review_figure_utils import MODEL_DISPLAY, find_font, repo_root_from_script


def setup_output(output_dir: Path) -> Path:
    table_dir = output_dir / "tables"
    assets_dir = output_dir / "assets"
    table_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)
    return table_dir


def as_float_series(frame: pd.DataFrame, column: str) -> pd.Series:
    return pd.to_numeric(frame[column], errors="coerce")


def markdown_table(df: pd.DataFrame) -> str:
    if df.empty:
        return "_No rows._"
    headers = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for _, row in df.iterrows():
        values = []
        for col in df.columns:
            value = row[col]
            if pd.isna(value):
                values.append("")
            elif isinstance(value, float):
                values.append(f"{value:.3f}".rstrip("0").rstrip("."))
            else:
                values.append(str(value))
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def display_models(model_string: str) -> str:
    models = [MODEL_DISPLAY.get(item, item) for item in str(model_string).split(";") if item]
    return " + ".join(models)


def draw_structure_grid(rows: pd.DataFrame, out_png: Path) -> None:
    cols = 4
    cell_w = 430
    cell_h = 360
    mol_h = 225
    pad = 16
    rows = rows.reset_index(drop=True)
    grid_rows = int(np.ceil(len(rows) / cols))
    canvas = Image.new("RGB", (cols * cell_w, grid_rows * cell_h), "white")
    draw = ImageDraw.Draw(canvas)
    title_font = find_font(20, bold=True)
    meta_font = find_font(16)
    small_font = find_font(14)

    for idx, row in rows.iterrows():
        r = idx // cols
        c = idx % cols
        x0 = c * cell_w
        y0 = r * cell_h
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
        label_id = row.get("blind_id")
        if pd.isna(label_id) or not str(label_id):
            label_id = row["candidate_id"]
        label = f"{label_id}  models {int(row['model_count'])}/5"
        draw.text((x0 + pad, y0 + mol_h + 26), label, fill=(24, 45, 58), font=title_font)
        meta = f"{row['family']} | {row['formula']} | score {row.get('practical_score', np.nan):.2f}"
        draw.text((x0 + pad, y0 + mol_h + 55), meta, fill=(57, 76, 91), font=meta_font)
        cas = row.get("cas_numbers")
        if pd.isna(cas) or not str(cas):
            cas = "CAS pending"
        tier_map = {
            "primary_5model_top50": "5-model top50",
            "backup_ge4_top20": ">=4 models top20",
            "extended_ge3_top20": ">=3 models top20",
            "best_triplet_top20": "Claude+Gemini+MiniMax top20",
        }
        tier = tier_map.get(str(row.get("recommendation_tier", "")), str(row.get("recommendation_tier", "")))
        draw.text((x0 + pad, y0 + mol_h + 81), str(cas), fill=(80, 94, 105), font=small_font)
        draw.text((x0 + pad, y0 + mol_h + 103), tier, fill=(80, 94, 105), font=small_font)

    canvas.save(out_png)


def build_ranked_pool(pool_csv: Path, availability_csv: Path, availability_weight: float) -> pd.DataFrame:
    pool = pd.read_csv(pool_csv)
    availability = pd.read_csv(availability_csv)[
        [
            "candidate_id",
            "availability_status",
            "availability_score_0to5",
            "cas_numbers",
            "supplier_count",
            "evidence_count",
            "pubchem_cid",
            "pubchem_title",
            "needs_manual_review",
        ]
    ]
    pool = pool.drop(columns=[c for c in ["availability_status", "availability_score_0to5"] if c in pool.columns])
    ranked = pool.merge(availability, on="candidate_id", how="left")
    ranked["availability_score_0to5"] = as_float_series(ranked, "availability_score_0to5")
    for column in ["model_rank_score_0to100", "llm_score_0to100", "rank"]:
        ranked[column] = as_float_series(ranked, column)
    ranked["combined_recalc_0to100"] = (
        (1.0 - availability_weight) * ranked["model_rank_score_0to100"]
        + availability_weight * ranked["availability_score_0to5"].clip(0, 5) * 20.0
    )
    ranked["_rank_for_sort"] = -ranked["rank"].fillna(999)
    ranked_frames = []
    for model, sub in ranked.groupby("model_tag", sort=True):
        sub = sub.sort_values(
            ["combined_recalc_0to100", "model_rank_score_0to100", "llm_score_0to100", "_rank_for_sort", "candidate_id"],
            ascending=[False, False, False, False, False],
        ).copy()
        sub["model_rank_recalc"] = range(1, len(sub) + 1)
        ranked_frames.append(sub)
    return pd.concat(ranked_frames, ignore_index=True).drop(columns=["_rank_for_sort"])


def load_expert_scores(score_dir: Path, review_dir: Path) -> pd.DataFrame:
    long_df, _qc = read_score_exports(score_dir)
    blind_packet = pd.read_csv(review_dir / "blind_packet_draft.csv")
    scores = summarize_scores(long_df, blind_packet)["molecule_summary"].copy()
    return scores[
        [
            "blind_id",
            "practical_score",
            "consensus_score",
            "mean_overall",
            "mean_synthesis",
            "keep_count",
            "reviewer_count",
        ]
    ]


def summarize_consensus(
    ranked: pd.DataFrame,
    n: int,
    private_map: pd.DataFrame,
    expert_scores: pd.DataFrame,
) -> pd.DataFrame:
    top = ranked.loc[ranked["model_rank_recalc"] <= n].copy()
    grouped = (
        top.groupby("candidate_id")
        .agg(
            model_count=("model_tag", "nunique"),
            models=("model_tag", lambda x: ";".join(sorted(set(str(v) for v in x)))),
            best_rank=("model_rank_recalc", "min"),
            worst_rank=("model_rank_recalc", "max"),
            mean_rank=("model_rank_recalc", "mean"),
            best_combined_0to100=("combined_recalc_0to100", "max"),
            mean_combined_0to100=("combined_recalc_0to100", "mean"),
            smiles=("smiles", "first"),
            formula=("formula", "first"),
            family=("electrolyte_family", "first"),
            availability_score_0to5=("availability_score_0to5", "first"),
            availability_status=("availability_status", "first"),
            cas_numbers=("cas_numbers", "first"),
            supplier_count=("supplier_count", "first"),
            evidence_count=("evidence_count", "first"),
            risk_flags=("risk_flags", lambda x: ";".join(sorted({str(v) for v in x if pd.notna(v)}))),
        )
        .reset_index()
    )
    grouped["topN"] = n
    grouped = grouped.merge(private_map[["blind_id", "candidate_id", "analysis_id"]], on="candidate_id", how="left")
    grouped = grouped.merge(expert_scores, on="blind_id", how="left")
    grouped["is_reviewed"] = grouped["blind_id"].notna()
    grouped["display_models"] = grouped["models"].map(display_models)
    return grouped.sort_values(
        ["model_count", "best_combined_0to100", "mean_combined_0to100", "best_rank"],
        ascending=[False, False, False, True],
    ).reset_index(drop=True)


def build_topn_summary(consensus_by_n: dict[int, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for n, frame in consensus_by_n.items():
        rows.append(
            {
                "topN": n,
                "unique_candidates": int(frame.shape[0]),
                "model_count_5": int((frame["model_count"] == 5).sum()),
                "model_count_4": int((frame["model_count"] == 4).sum()),
                "model_count_3": int((frame["model_count"] == 3).sum()),
                "model_count_2": int((frame["model_count"] == 2).sum()),
                "model_count_1": int((frame["model_count"] == 1).sum()),
                "count_ge5": int((frame["model_count"] >= 5).sum()),
                "count_ge4": int((frame["model_count"] >= 4).sum()),
                "count_ge3": int((frame["model_count"] >= 3).sum()),
                "count_ge2": int((frame["model_count"] >= 2).sum()),
            }
        )
    return pd.DataFrame(rows)


def build_five_model_table(consensus_by_n: dict[int, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for n, frame in consensus_by_n.items():
        five = frame.loc[frame["model_count"] == 5].copy()
        for _, row in five.iterrows():
            record = row.to_dict()
            record["observed_at_topN"] = n
            rows.append(record)
    all_rows = pd.DataFrame(rows)
    if all_rows.empty:
        return all_rows
    earliest = all_rows.groupby("candidate_id")["observed_at_topN"].min().rename("earliest_topN").reset_index()
    out = all_rows.merge(earliest, on="candidate_id", how="left")
    out = out.loc[out["observed_at_topN"] == out["earliest_topN"]].copy()
    return out.sort_values(["earliest_topN", "best_combined_0to100", "mean_combined_0to100"], ascending=[True, False, False])


def build_fixed_model_set_summary(ranked: pd.DataFrame, top_ns: list[int], subset_sizes: list[int]) -> pd.DataFrame:
    rows = []
    for n in top_ns:
        top = ranked.loc[ranked["model_rank_recalc"] <= n].copy()
        model_sets = {model: set(sub["candidate_id"]) for model, sub in top.groupby("model_tag")}
        models = sorted(model_sets)
        for subset_size in subset_sizes:
            for combo in combinations(models, subset_size):
                intersection = set.intersection(*(model_sets[model] for model in combo))
                rows.append(
                    {
                        "topN": n,
                        "subset_size": subset_size,
                        "models": ";".join(combo),
                        "display_models": display_models(";".join(combo)),
                        "intersection_count": len(intersection),
                        "intersection_rate_of_topN": len(intersection) / n,
                        "candidate_ids": ";".join(sorted(intersection)),
                    }
                )
    return pd.DataFrame(rows).sort_values(
        ["topN", "subset_size", "intersection_count", "display_models"],
        ascending=[True, False, False, True],
    )


def build_recommended_pool(consensus_by_n: dict[int, pd.DataFrame]) -> pd.DataFrame:
    strict_top50 = consensus_by_n[50].loc[consensus_by_n[50]["model_count"] == 5].copy()
    strict_top50["recommendation_tier"] = "primary_5model_top50"
    top20_ge4 = consensus_by_n[20].loc[consensus_by_n[20]["model_count"] >= 4].copy()
    top20_ge4["recommendation_tier"] = "backup_ge4_top20"
    top20_ge3 = consensus_by_n[20].loc[consensus_by_n[20]["model_count"] >= 3].copy()
    top20_ge3["recommendation_tier"] = "extended_ge3_top20"
    combined = pd.concat([strict_top50, top20_ge4, top20_ge3], ignore_index=True)
    priority = {"primary_5model_top50": 1, "backup_ge4_top20": 2, "extended_ge3_top20": 3}
    combined["_tier_rank"] = combined["recommendation_tier"].map(priority)
    combined = combined.sort_values(["candidate_id", "_tier_rank"]).drop_duplicates("candidate_id", keep="first")
    return combined.sort_values(
        ["_tier_rank", "model_count", "practical_score", "best_combined_0to100"],
        ascending=[True, False, False, False],
    ).drop(columns=["_tier_rank"])


def validate_top20_reconstruction(ranked: pd.DataFrame, review_dir: Path) -> dict[str, object]:
    review_top20 = pd.read_csv(review_dir / "per_model_topn.csv")
    result: dict[str, object] = {"all_match": True, "models": {}}
    for model in sorted(review_top20["model_tag"].unique()):
        recalculated = set(ranked.loc[(ranked["model_tag"] == model) & (ranked["model_rank_recalc"] <= 20), "candidate_id"])
        actual = set(review_top20.loc[review_top20["model_tag"] == model, "candidate_id"])
        match = recalculated == actual
        result["models"][model] = {
            "match": match,
            "extra_recalculated": sorted(recalculated - actual),
            "missing_recalculated": sorted(actual - recalculated),
        }
        result["all_match"] = bool(result["all_match"] and match)
    return result


def write_report(
    output_dir: Path,
    topn_summary: pd.DataFrame,
    top20_high: pd.DataFrame,
    five_model: pd.DataFrame,
    fixed_summary: pd.DataFrame,
    recommended: pd.DataFrame,
    validation: dict[str, object],
    availability_weight: float,
) -> None:
    topn_table = (
        topn_summary[
            ["topN", "unique_candidates", "count_ge5", "count_ge4", "count_ge3", "count_ge2"]
        ]
        .rename(
            columns={
                "topN": "Top N per model",
                "unique_candidates": "Unique candidates",
                "count_ge5": "Hit by all 5 models",
                "count_ge4": "Hit by >=4 models",
                "count_ge3": "Hit by >=3 models",
                "count_ge2": "Hit by >=2 models",
            }
        )
        .copy()
    )
    top20_table = (
        top20_high[
            [
                "blind_id",
                "candidate_id",
                "model_count",
                "display_models",
                "smiles",
                "formula",
                "family",
                "practical_score",
                "keep_count",
                "availability_score_0to5",
                "cas_numbers",
            ]
        ]
        .rename(
            columns={
                "blind_id": "Blind ID",
                "candidate_id": "Candidate ID",
                "model_count": "Models hitting",
                "display_models": "Which models",
                "smiles": "SMILES",
                "formula": "Formula",
                "family": "Family",
                "practical_score": "Expert practical score",
                "keep_count": "Keep votes",
                "availability_score_0to5": "Availability",
                "cas_numbers": "CAS",
            }
        )
        .copy()
    )
    five_table = (
        five_model.loc[five_model["earliest_topN"] <= 50][
            [
                "earliest_topN",
                "blind_id",
                "candidate_id",
                "smiles",
                "formula",
                "family",
                "worst_rank",
                "practical_score",
                "keep_count",
                "availability_score_0to5",
                "cas_numbers",
            ]
        ]
        .rename(
            columns={
                "earliest_topN": "First appears at topN",
                "blind_id": "Blind ID",
                "candidate_id": "Candidate ID",
                "smiles": "SMILES",
                "formula": "Formula",
                "family": "Family",
                "worst_rank": "Worst rank across the 5 models",
                "practical_score": "Expert practical score",
                "keep_count": "Keep votes",
                "availability_score_0to5": "Availability",
                "cas_numbers": "CAS",
            }
        )
        .copy()
    )
    triplet_top20 = (
        fixed_summary.loc[(fixed_summary["topN"] == 20) & (fixed_summary["subset_size"] == 3)]
        .sort_values(["intersection_count", "display_models"], ascending=[False, True])[
            ["display_models", "intersection_count", "intersection_rate_of_topN", "candidate_ids"]
        ]
        .rename(
            columns={
                "display_models": "Fixed model triplet",
                "intersection_count": "Shared candidates",
                "intersection_rate_of_topN": "Intersection rate",
                "candidate_ids": "Candidate ID",
            }
        )
        .copy()
    )
    triplet_best = (
        fixed_summary.loc[fixed_summary["subset_size"] == 3]
        .sort_values(["topN", "intersection_count", "display_models"], ascending=[True, False, True])
        .groupby("topN")
        .head(1)[["topN", "display_models", "intersection_count", "intersection_rate_of_topN", "candidate_ids"]]
        .rename(
            columns={
                "topN": "Top N per model",
                "display_models": "Best triplet at this threshold",
                "intersection_count": "Shared candidates",
                "intersection_rate_of_topN": "Intersection rate",
                "candidate_ids": "Candidate ID",
            }
        )
        .copy()
    )
    tier_name = {
        "primary_5model_top50": "Primary: five-model consensus (within top50)",
        "backup_ge4_top20": "Backup: >=4 models in the current top20",
        "extended_ge3_top20": "Extended: >=3 models in the current top20",
    }
    rec_table = (
        recommended[
            [
                "recommendation_tier",
                "blind_id",
                "candidate_id",
                "model_count",
                "display_models",
                "smiles",
                "formula",
                "family",
                "practical_score",
                "keep_count",
                "availability_score_0to5",
                "cas_numbers",
            ]
        ]
        .copy()
    )
    rec_table["recommendation_tier"] = rec_table["recommendation_tier"].map(tier_name).fillna(rec_table["recommendation_tier"])
    rec_table = rec_table.rename(
        columns={
            "recommendation_tier": "Recommended tier",
            "blind_id": "Blind ID",
            "candidate_id": "Candidate ID",
            "model_count": "Models hitting",
            "display_models": "Which models",
            "smiles": "SMILES",
            "formula": "Formula",
            "family": "Family",
            "practical_score": "Expert practical score",
            "keep_count": "Keep votes",
            "availability_score_0to5": "Availability",
            "cas_numbers": "CAS",
        }
    )
    lines = [
        "# Multi-model consensus, re-analysed: version for discussion",
        "",
        "## The short answer",
        "",
        "The suggestion holds: recommendations should start from molecules several models picked together, not from ranking the union of five top20 lists. The data supports that, and it also shows consensus cannot decide the experimental candidates on its own - the one molecule all five models agree on in the top20 scores poorly with the experts.",
        "",
        "## The three questions this version answers",
        "",
        "1. Is there a five-model intersection in the current top20? Yes, one.",
        "2. Fixing three models, which triplet intersects most? In the current top20 it is Claude + Gemini + MiniMax, with 4 shared candidates.",
        "3. Does widening to top30/top40/top50 grow the five-model intersection much? top30 gives 2 and top50 gives 3; top40 is the same as top30.",
        "",
        "## How the numbers are counted",
        "",
        f"- Traced back from each model's top200 pool and re-ranked with the current primary commercial-availability weight `{availability_weight:.2f}`.",
        "- The ranking formula matches the existing review packet: `0.90 * model score + 0.10 * availability score * 20`.",
        f"- The top20 rebuild check is `{validation['all_match']}`, so the top20 recomputed here matches the current blind packet exactly.",
        "",
        "## 1. How large is the intersection at each topN threshold?",
        "",
        markdown_table(topn_table),
        "",
        "Reading it: `Top N per model` means each model contributes its own first N candidates, and the intersection is taken over candidate IDs. `Hit by all 5 models` is the strictest consensus.",
        "",
        "## 2. In the current top20, which models make up each >=3-model consensus?",
        "",
        markdown_table(top20_table),
        "",
        "The `Which models` column answers exactly which models agreed. B033, for example, was picked by Claude + Gemini + MiniMax.",
        "",
        "## 3. Does fixing three models raise the intersection rate?",
        "",
        "All triplets under the current top20 are below. Intersection rate = shared candidates / 20.",
        "",
        markdown_table(triplet_top20),
        "",
        "The triplet with the largest intersection at each topN threshold:",
        "",
        markdown_table(triplet_best),
        "",
        "Conclusion: to raise the intersection rate by fixing three models, Claude + Gemini + MiniMax is the strongest triplet in this data - at the cost of the robustness that comes from all five models agreeing.",
        "",
        "## 4. How do five-model consensus molecules appear as topN widens?",
        "",
        markdown_table(five_table),
        "",
        "top20 has only B046; top30 adds B005; top50 adds B033. B046 has all five models behind it but a low expert practical score, so it is not recommended as the first experimental candidate.",
        "",
        "## 5. Structures of the consensus candidates",
        "",
        "![Consensus candidate structures](assets/consensus_structures.png)",
        "",
        "## 6. Suggested candidate pool for discussion",
        "",
        "This table is a discussion pool, not the final experimental list. Settle first whether the primary line is the five-model top50; if that yields too few, add the >=4-model and >=3-model consensus molecules from the top20.",
        "",
        markdown_table(rec_table),
        "",
        "## Suggested change to the procedure",
        "",
        "1. Stop using the union of five top20 lists as the main recommendation pool.",
        "2. Stratify by consensus strength first: five models > four > three.",
        "3. Within a tier, rank by expert practical score, synthesis/purchase feasibility, safety and the risk annotations.",
        "4. To insist on all five models, look at the five-model intersection at top30 or top50. To raise the intersection rate and accept fewer models, discuss the Claude + Gemini + MiniMax triplet.",
        "",
    ]
    (output_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")


def write_report_brief(
    output_dir: Path,
    topn_summary: pd.DataFrame,
    top20_high: pd.DataFrame,
    five_model: pd.DataFrame,
    fixed_summary: pd.DataFrame,
    best_triplet_rows: pd.DataFrame,
    validation: dict[str, object],
    availability_weight: float,
) -> None:
    topn_table = (
        topn_summary[["topN", "count_ge5", "count_ge4", "count_ge3", "unique_candidates"]]
        .rename(
            columns={
                "topN": "Top N per model",
                "count_ge5": "5-model intersection",
                "count_ge4": ">=4-model intersection",
                "count_ge3": ">=3-model intersection",
                "unique_candidates": "Union, deduplicated",
            }
        )
        .copy()
    )
    five_table = (
        five_model.loc[five_model["earliest_topN"] <= 50][
            ["earliest_topN", "blind_id", "candidate_id", "smiles", "formula", "family", "practical_score", "keep_count", "cas_numbers"]
        ]
        .rename(
            columns={
                "earliest_topN": "topN where it first enters the 5-model intersection",
                "blind_id": "Blind ID",
                "candidate_id": "Candidate ID",
                "smiles": "SMILES",
                "formula": "Formula",
                "family": "Family",
                "practical_score": "Expert practical score",
                "keep_count": "Keep votes",
                "cas_numbers": "CAS",
            }
        )
        .copy()
    )
    top20_table = (
        top20_high[
            ["blind_id", "candidate_id", "model_count", "display_models", "smiles", "practical_score", "keep_count", "cas_numbers"]
        ]
        .rename(
            columns={
                "blind_id": "Blind ID",
                "candidate_id": "Candidate ID",
                "model_count": "Models hitting",
                "display_models": "Models hitting",
                "smiles": "SMILES",
                "practical_score": "Expert practical score",
                "keep_count": "Keep votes",
                "cas_numbers": "CAS",
            }
        )
        .copy()
    )
    triplet_name = "Claude + Gemini + MiniMax"
    triplet_table = (
        fixed_summary.loc[fixed_summary["models"] == "claude;gemini;minimax"][
            ["topN", "intersection_count", "intersection_rate_of_topN", "candidate_ids"]
        ]
        .rename(
            columns={
                "topN": "Top N per model",
                "intersection_count": "Fixed-triplet intersection",
                "intersection_rate_of_topN": "Intersection rate",
                "candidate_ids": "Candidate ID",
            }
        )
        .copy()
    )
    triplet_molecule_table = (
        best_triplet_rows[
            ["blind_id", "candidate_id", "smiles", "formula", "family", "model_count", "practical_score", "keep_count", "cas_numbers"]
        ]
        .rename(
            columns={
                "blind_id": "Blind ID",
                "candidate_id": "Candidate ID",
                "smiles": "SMILES",
                "formula": "Formula",
                "family": "Family",
                "model_count": "Hits among the 5 models",
                "practical_score": "Expert practical score",
                "keep_count": "Keep votes",
                "cas_numbers": "CAS",
            }
        )
        .copy()
    )
    b046 = top20_high.loc[top20_high["blind_id"] == "B046"].iloc[0]
    b046_score = float(b046["practical_score"])
    b046_keep = int(b046["keep_count"])
    reviewer_count = int(b046["reviewer_count"])
    lines = [
        "# Multi-model consensus screening: briefing",
        "",
        "## Approach",
        "",
        "- Five models screened the same candidate cards, with the same v006 prompt and the same batch settings.",
        "- The five models are Claude, Gemini, GPT, Qwen and MiniMax.",
        "- Each model ranks independently; the current blind packet takes each model's top20.",
        "- The intersection is taken over those five top20 lists. Exactly one molecule is currently hit by all five.",
        "",
        "## Intersections in the current top20",
        "",
        "- All five models: 1, `B046 / VS_C02713`.",
        "- At least four models: 4.",
        "- At least three models: 7.",
        "- The top20 rebuild check returned `True`, so these counts agree with the current blind packet.",
        "",
        markdown_table(top20_table),
        "",
        "## How the intersection changes as topN widens",
        "",
        markdown_table(topn_table),
        "",
        "The five-model intersection grows to 2 at top30, stays at 2 at top40, and reaches 3 at top50. So insisting on five-model consensus does not force a smaller model set - comparing top30 or top50 is the alternative.",
        "",
        "## Five-model consensus molecules within top50",
        "",
        markdown_table(five_table),
        "",
        "## Intersections for a fixed model triplet",
        "",
        f"Using the current top20, the triplet with the largest intersection is `{triplet_name}`, with 4 shared candidates.",
        "",
        markdown_table(triplet_table),
        "",
        "The 4 molecules in that triplet:",
        "",
        markdown_table(triplet_molecule_table),
        "",
        "![Structures in the fixed-triplet intersection](assets/best_triplet_structures.png)",
        "",
        "## How this lines up with the expert scores",
        "",
        f"- `B046 / VS_C02713`, the only five-model intersection in the top20, was scored by the experts: practical score {b046_score:.2f}, keep votes {b046_keep}/{reviewer_count}.",
        "- `B026 / VS_C16874`, in the fixed-triplet intersection, has an expert practical score of 3.69 - the highest in that group.",
        "- `B005 / VS_C01838`, `B033 / VS_C01909` and `B046 / VS_C02713` from that intersection are also five-model consensus molecules within top50.",
        "- Model consensus and expert scoring therefore do not fully agree. Consensus works as the entrance to a candidate pool; the final recommendation still needs the expert scores, purchasability, safety and the risk annotations.",
        "",
        "## Expert-score Top10 for reference",
        "",
        "![Expert-score Top10 structures](assets/expert_top10_structures.png)",
        "",
        "## Recommendations",
        "",
        "1. Stratify by model consensus rather than using the union of five top20 lists directly.",
        "2. Keeping all five models, compare the five-model intersection at top30 or top50.",
        "3. To raise the intersection rate with a fixed triplet, Claude + Gemini + MiniMax is the candidate - at the cost of coverage across model sources.",
        "4. Do not let the intersection alone decide the experimental candidates; keep combining it with expert scores and purchase feasibility.",
        "",
    ]
    (output_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")


def build(args: argparse.Namespace) -> None:
    table_dir = setup_output(args.output_dir)
    assets_dir = args.output_dir / "assets"
    obsolete_subset = table_dir / "subset_top20.csv"
    if obsolete_subset.exists():
        obsolete_subset.unlink()
    obsolete_consensus_png = assets_dir / "consensus_structures.png"
    if obsolete_consensus_png.exists():
        obsolete_consensus_png.unlink()
    for obsolete_name in ["recommended_pool.csv", "ranked_top200_recalc.csv"]:
        obsolete_file = table_dir / obsolete_name
        if obsolete_file.exists():
            obsolete_file.unlink()
    ranked = build_ranked_pool(args.pool_csv, args.availability_csv, args.availability_weight)
    private_map = pd.read_csv(args.review_dir / "private_map.csv")
    expert_scores = load_expert_scores(args.score_dir, args.review_dir)
    validation = validate_top20_reconstruction(ranked, args.review_dir)
    if not validation["all_match"]:
        raise RuntimeError(f"top20 reconstruction does not match review packet: {validation}")

    top_ns = [20, 30, 40, 50, 100, 200]
    consensus_by_n = {n: summarize_consensus(ranked, n, private_map, expert_scores) for n in top_ns}
    topn_summary = build_topn_summary(consensus_by_n)
    top20_high = consensus_by_n[20].loc[consensus_by_n[20]["model_count"] >= 3].copy()
    five_model = build_five_model_table(consensus_by_n)
    fixed_summary = build_fixed_model_set_summary(ranked, [20, 30, 40, 50], [4, 3])
    best_triplet = (
        fixed_summary.loc[(fixed_summary["topN"] == 20) & (fixed_summary["subset_size"] == 3)]
        .sort_values(["intersection_count", "display_models"], ascending=[False, True])
        .iloc[0]
    )
    best_triplet_ids = str(best_triplet["candidate_ids"]).split(";")
    best_triplet_rows = consensus_by_n[20].loc[consensus_by_n[20]["candidate_id"].isin(best_triplet_ids)].copy()
    best_triplet_rows["recommendation_tier"] = "best_triplet_top20"

    common_columns = [
        "topN",
        "blind_id",
        "candidate_id",
        "model_count",
        "models",
        "display_models",
        "best_rank",
        "worst_rank",
        "mean_rank",
        "best_combined_0to100",
        "mean_combined_0to100",
        "smiles",
        "formula",
        "family",
        "availability_score_0to5",
        "availability_status",
        "cas_numbers",
        "supplier_count",
        "evidence_count",
        "practical_score",
        "consensus_score",
        "mean_overall",
        "mean_synthesis",
        "keep_count",
        "reviewer_count",
        "risk_flags",
        "analysis_id",
    ]
    rounded_export(topn_summary, table_dir / "topn_summary.csv")
    rounded_export(top20_high[common_columns], table_dir / "top20_ge3.csv")
    five_cols = ["earliest_topN", "observed_at_topN"] + common_columns[1:]
    rounded_export(five_model[five_cols], table_dir / "five_model.csv")
    rounded_export(fixed_summary, table_dir / "fixed_model_sets.csv")
    draw_structure_grid(best_triplet_rows, assets_dir / "best_triplet_structures.png")
    if args.expert_top10_image.exists():
        shutil.copyfile(args.expert_top10_image, assets_dir / "expert_top10_structures.png")

    write_report_brief(
        args.output_dir,
        topn_summary,
        top20_high,
        five_model,
        fixed_summary,
        best_triplet_rows,
        validation,
        args.availability_weight,
    )
    manifest = {
        "output_dir": str(args.output_dir),
        "pool_csv": str(args.pool_csv),
        "availability_csv": str(args.availability_csv),
        "review_dir": str(args.review_dir),
        "availability_weight": args.availability_weight,
        "top_ns": top_ns,
        "top20_reconstruction": validation,
        "outputs": {
            "report": "report.md",
            "topn_summary": "tables/topn_summary.csv",
            "top20_ge3": "tables/top20_ge3.csv",
            "five_model": "tables/five_model.csv",
            "fixed_model_sets": "tables/fixed_model_sets.csv",
            "best_triplet_structures": "assets/best_triplet_structures.png",
            "expert_top10_structures": "assets/expert_top10_structures.png",
        },
    }
    (args.output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    repo = repo_root_from_script()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pool-csv",
        type=Path,
        default=repo / "LLM_Virtual_Screening" / "reports" / "shortlists" / "li_v6_avail_pool_r1" / "per_model_topn.csv",
    )
    parser.add_argument(
        "--availability-csv",
        type=Path,
        default=repo / "LLM_Virtual_Screening" / "reports" / "availability" / "li_v6_avail_r1" / "availability_annotated.csv",
    )
    parser.add_argument(
        "--review-dir",
        type=Path,
        default=repo / "LLM_Virtual_Screening" / "reports" / "review" / "li_v6_weighted_review_r1",
    )
    parser.add_argument("--score-dir", type=Path, default=repo / "LLM_Virtual_Screening" / "scores")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=repo / "LLM_Virtual_Screening" / "reports" / "teacher_review" / "consensus_20260703",
    )
    parser.add_argument(
        "--expert-top10-image",
        type=Path,
        default=repo
        / "LLM_Virtual_Screening"
        / "reports"
        / "teacher_review"
        / "route_focus_20260703"
        / "assets"
        / "fig_top10_structures.png",
    )
    parser.add_argument("--availability-weight", type=float, default=0.10)
    args = parser.parse_args()
    if not 0.0 <= args.availability_weight <= 1.0:
        raise ValueError("--availability-weight must be between 0 and 1")
    build(args)


if __name__ == "__main__":
    main()
