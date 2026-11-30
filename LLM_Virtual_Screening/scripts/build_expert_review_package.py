"""Build an anonymized expert-review package for the LLM screening workflow."""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


SCORE_COLUMNS = ["structure", "additive", "interface", "safety", "synthesis", "overall"]
DECISION_ORDER = ["keep", "uncertain", "reject"]
FORBIDDEN_TEXT_PATTERNS = [
    r"\bclaude\b",
    r"\bgemini\b",
    r"\bgpt\b",
    r"\bminimax\b",
    r"\bqwen\b",
    r"VS_C\d+",
    r"\bcandidate_id\b",
    r"\bmodel_tag\b",
    r"\bllm_score\b",
    r"\bconfidence\b",
    r"\bmodel_rank\b",
]


def repo_root_from_script() -> Path:
    return Path(__file__).resolve().parents[2]


def read_score_exports(score_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    public_files = [
        (path.stem, path)
        for number in range(1, 6)
        if (path := score_dir / f"reviewer{number}.csv").is_file()
    ]
    files = public_files or [
        (f"reviewer_{idx:02d}", path)
        for idx, path in enumerate(sorted(score_dir.glob("*_scores-*.csv")), start=1)
    ]
    if not files:
        raise FileNotFoundError(f"No score CSV files found under {score_dir}")

    long_frames: list[pd.DataFrame] = []
    qc_rows = []
    for reviewer_id, path in files:
        df = pd.read_csv(path)
        missing_cols = sorted(set(["blind_id", *SCORE_COLUMNS, "decision", "comments"]) - set(df.columns))
        if missing_cols:
            raise ValueError(f"{path.name} is missing columns: {missing_cols}")
        df = df[["blind_id", *SCORE_COLUMNS, "decision", "comments"]].copy()
        for col in SCORE_COLUMNS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df["decision"] = df["decision"].fillna("").astype(str).str.strip().str.lower()
        df["comments"] = df["comments"].fillna("").astype(str)
        df["reviewer"] = reviewer_id
        long_frames.append(df)

        valid_scores = df[SCORE_COLUMNS].stack().dropna()
        out_of_range = int(((valid_scores < 1) | (valid_scores > 5)).sum())
        qc_rows.append(
            {
                "reviewer": reviewer_id,
                "rows": len(df),
                "unique_blind_ids": df["blind_id"].nunique(),
                "duplicate_blind_ids": int(df["blind_id"].duplicated().sum()),
                "missing_score_cells": int(df[SCORE_COLUMNS].isna().sum().sum()),
                "out_of_range_score_cells": out_of_range,
                "invalid_decision_rows": int((~df["decision"].isin(DECISION_ORDER)).sum()),
                "nonempty_comments": int((df["comments"].str.strip() != "").sum()),
            }
        )

    long_df = pd.concat(long_frames, ignore_index=True)
    qc_df = pd.DataFrame(qc_rows)
    expected_ids = set(long_df["blind_id"].dropna().unique())
    for reviewer, sub in long_df.groupby("reviewer"):
        missing = sorted(expected_ids - set(sub["blind_id"]))
        if missing:
            qc_df.loc[qc_df["reviewer"] == reviewer, "missing_blind_ids"] = ";".join(missing)
        else:
            qc_df.loc[qc_df["reviewer"] == reviewer, "missing_blind_ids"] = ""
    return long_df, qc_df


def summarize_scores(long_df: pd.DataFrame, blind_packet: pd.DataFrame) -> dict[str, pd.DataFrame]:
    reviewer_rows = []
    for reviewer, sub in long_df.groupby("reviewer"):
        row = {"reviewer": reviewer, "molecules_scored": int(len(sub))}
        for col in SCORE_COLUMNS:
            row[f"mean_{col}"] = sub[col].mean()
            row[f"sd_{col}"] = sub[col].std(ddof=0)
        row["mean_all_dimensions"] = sub[SCORE_COLUMNS].mean(axis=1).mean()
        for decision in DECISION_ORDER:
            row[f"{decision}_count"] = int((sub["decision"] == decision).sum())
        reviewer_rows.append(row)
    reviewer_summary = pd.DataFrame(reviewer_rows)

    decision_value = {"keep": 1.0, "uncertain": 0.5, "reject": 0.0}
    scored = long_df.copy()
    scored["mean_all_dimensions_row"] = scored[SCORE_COLUMNS].mean(axis=1)
    scored["decision_value"] = scored["decision"].map(decision_value)

    agg = scored.groupby("blind_id").agg(
        reviewer_count=("reviewer", "nunique"),
        mean_structure=("structure", "mean"),
        mean_additive=("additive", "mean"),
        mean_interface=("interface", "mean"),
        mean_safety=("safety", "mean"),
        mean_synthesis=("synthesis", "mean"),
        mean_overall=("overall", "mean"),
        consensus_score=("mean_all_dimensions_row", "mean"),
        score_sd=("mean_all_dimensions_row", lambda x: x.std(ddof=0)),
        decision_support=("decision_value", "mean"),
        keep_count=("decision", lambda x: int((x == "keep").sum())),
        uncertain_count=("decision", lambda x: int((x == "uncertain").sum())),
        reject_count=("decision", lambda x: int((x == "reject").sum())),
    )
    agg = agg.reset_index()
    agg["keep_rate"] = agg["keep_count"] / agg["reviewer_count"]
    agg["reject_rate"] = agg["reject_count"] / agg["reviewer_count"]
    agg["practical_score"] = (
        0.05 * agg["mean_structure"]
        + 0.20 * agg["mean_additive"]
        + 0.20 * agg["mean_interface"]
        + 0.10 * agg["mean_safety"]
        + 0.20 * agg["mean_synthesis"]
        + 0.25 * agg["mean_overall"]
    )
    agg["rank_prelim"] = (
        agg.sort_values(
            ["practical_score", "consensus_score", "keep_rate", "score_sd"],
            ascending=[False, False, False, True],
        )
        .reset_index(drop=True)
        .index
        + 1
    )

    public_cols = [
        "blind_id",
        "formula",
        "structural_family",
        "mw",
        "n_fluorine",
        "n_oxygen",
        "n_nitrogen",
        "n_sulfur",
        "dft_HOMO_eV",
        "dft_LUMO_eV",
        "dft_gap_eV",
        "dft_dipole_moment_debye",
        "dft_esp_max_kcal_mol",
        "dft_esp_min_kcal_mol",
        "dft_esp_variance_kcal2_mol2",
        "dft_volume_ang3",
    ]
    merged = agg.merge(blind_packet[public_cols], on="blind_id", how="left")
    merged = merged.sort_values(
        ["practical_score", "consensus_score", "keep_rate", "score_sd"],
        ascending=[False, False, False, True],
    ).reset_index(drop=True)
    merged["rank_prelim"] = np.arange(1, len(merged) + 1)

    dim_summary = pd.DataFrame(
        [
            {
                "dimension": col,
                "mean_score": long_df[col].mean(),
                "sd_score": long_df[col].std(ddof=0),
                "min_score": long_df[col].min(),
                "max_score": long_df[col].max(),
            }
            for col in SCORE_COLUMNS
        ]
    )

    decision_summary = (
        long_df.groupby(["reviewer", "decision"]).size().unstack(fill_value=0).reindex(columns=DECISION_ORDER, fill_value=0)
    )
    decision_summary = decision_summary.reset_index()

    comments = long_df[long_df["comments"].str.strip() != ""][
        ["reviewer", "blind_id", "comments"]
    ].sort_values(["blind_id", "reviewer"])

    return {
        "reviewer_summary": reviewer_summary,
        "molecule_summary": merged,
        "top_blind": merged.head(30).copy(),
        "dimension_summary": dim_summary,
        "decision_summary": decision_summary,
        "comments": comments,
    }


def rounded_export(df: pd.DataFrame, path: Path) -> None:
    out = df.copy()
    for col in out.select_dtypes(include=[np.number]).columns:
        out[col] = out[col].map(lambda x: round(float(x), 4) if pd.notna(x) and math.isfinite(float(x)) else x)
    out.to_csv(path, index=False, encoding="utf-8-sig")


def markdown_table(df: pd.DataFrame) -> str:
    """Render a small dataframe as GitHub-flavored Markdown without tabulate."""
    if df.empty:
        return "_No rows._"
    headers = [str(col) for col in df.columns]
    rows = []
    for _, row in df.iterrows():
        rendered = []
        for col in df.columns:
            value = row[col]
            if pd.isna(value):
                text = ""
            elif isinstance(value, float):
                text = f"{value:.3f}".rstrip("0").rstrip(".")
            else:
                text = str(value)
            rendered.append(text.replace("|", "\\|").replace("\n", " "))
        rows.append(rendered)
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def setup_output_dir(output_dir: Path) -> tuple[Path, Path, Path]:
    assets = output_dir / "assets"
    tables = output_dir / "tables"
    output_dir.mkdir(parents=True, exist_ok=True)
    assets.mkdir(parents=True, exist_ok=True)
    tables.mkdir(parents=True, exist_ok=True)
    return output_dir, assets, tables


def copy_existing_figures(repo: Path, assets: Path) -> list[tuple[str, str]]:
    sources = [
        (
            "workflow.png",
            "ideas/manuscript/figures/main/fig2_integrated_workflow_draft/fig2_integrated_workflow_draft_v1.png",
            "Integrated workflow overview",
        ),
        (
            "space.png",
            "ideas/manuscript/figures/main/fig3_molecular_space_draft/fig3_molecular_space_draft_v1.png",
            "Seed molecular-space definition",
        ),
        (
            "generation.png",
            "ideas/manuscript/figures/main/fig4_staged_generation_draft/fig4_staged_generation_draft_v1.png",
            "Staged molecular-space expansion",
        ),
        (
            "screening.png",
            "ideas/manuscript/figures/main/fig5_dft_llm_screening_draft/fig5_dft_llm_screening_draft_v1.png",
            "DFT and LLM screening funnel",
        ),
    ]
    copied = []
    for target, rel_source, title in sources:
        src = repo / rel_source
        if src.exists():
            shutil.copyfile(src, assets / target)
            copied.append((target, title))
    return copied


def plot_score_figures(tables: dict[str, pd.DataFrame], assets: Path) -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "figure.dpi": 160,
        }
    )

    reviewer = tables["reviewer_summary"].copy().sort_values("reviewer")
    heat = reviewer[[f"mean_{c}" for c in SCORE_COLUMNS]].to_numpy(dtype=float)
    fig, ax = plt.subplots(figsize=(6.4, 2.8))
    im = ax.imshow(heat, vmin=1, vmax=5, cmap="YlGnBu", aspect="auto")
    ax.set_xticks(np.arange(len(SCORE_COLUMNS)), SCORE_COLUMNS, rotation=35, ha="right")
    ax.set_yticks(np.arange(len(reviewer)), reviewer["reviewer"])
    for i in range(heat.shape[0]):
        for j in range(heat.shape[1]):
            ax.text(j, i, f"{heat[i, j]:.2f}", ha="center", va="center", fontsize=7)
    ax.set_title("Mean score by anonymous reviewer and dimension")
    cbar = fig.colorbar(im, ax=ax, fraction=0.025, pad=0.02)
    cbar.set_label("Mean score")
    fig.tight_layout()
    fig.savefig(assets / "score_heatmap.png", bbox_inches="tight")
    plt.close(fig)

    decision = tables["decision_summary"].copy().sort_values("reviewer")
    fig, ax = plt.subplots(figsize=(5.6, 2.8))
    bottom = np.zeros(len(decision))
    colors = {"keep": "#3c8d6b", "uncertain": "#c9a646", "reject": "#b95f5f"}
    for col in DECISION_ORDER:
        vals = decision[col].to_numpy(dtype=float)
        ax.bar(decision["reviewer"], vals, bottom=bottom, label=col, color=colors[col], width=0.62)
        bottom += vals
    ax.set_ylabel("Molecules")
    ax.set_title("Decision distribution")
    ax.legend(ncol=3, frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.18))
    fig.tight_layout()
    fig.savefig(assets / "decision_dist.png", bbox_inches="tight")
    plt.close(fig)

    top = tables["top_blind"].head(20).copy()
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    top = top.sort_values("practical_score")
    ax.barh(top["blind_id"], top["practical_score"], color="#4d7f95")
    ax.set_xlim(1, 5)
    ax.set_xlabel("Preliminary practical score")
    ax.set_title("Top blind candidates from current scores")
    for y, val in enumerate(top["practical_score"]):
        ax.text(val + 0.03, y, f"{val:.2f}", va="center", fontsize=7)
    fig.tight_layout()
    fig.savefig(assets / "top_blind.png", bbox_inches="tight")
    plt.close(fig)

    dim = tables["dimension_summary"].copy()
    fig, ax = plt.subplots(figsize=(5.8, 2.8))
    ax.bar(dim["dimension"], dim["mean_score"], yerr=dim["sd_score"], color="#7899b4", capsize=3)
    ax.set_ylim(1, 5)
    ax.set_ylabel("Score")
    ax.set_title("Overall dimension means across four score exports")
    ax.tick_params(axis="x", rotation=30)
    fig.tight_layout()
    fig.savefig(assets / "dim_means.png", bbox_inches="tight")
    plt.close(fig)


def copy_blank_html(source_html: Path, target_html: Path) -> None:
    html = source_html.read_text(encoding="utf-8")
    html = re.sub(
        r'const storageKey = "blind_review_scores::([^"]+)";',
        'const storageKey = "expert_blank_review_scores::\\1::blank_20260702";',
        html,
        count=1,
    )
    html = re.sub(
        r'<script id="embeddedReviewState" type="application/json">.*?</script>',
        '<script id="embeddedReviewState" type="application/json">{}</script>',
        html,
        count=1,
        flags=re.S,
    )
    target_html.write_text(html, encoding="utf-8")


def get_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def write_markdown(
    output_dir: Path,
    copied_figures: list[tuple[str, str]],
    tables: dict[str, pd.DataFrame],
    qc_df: pd.DataFrame,
    solvent_df: pd.DataFrame,
    manifest: dict,
) -> None:
    molecule_summary = tables["molecule_summary"]
    reviewer_summary = tables["reviewer_summary"]
    dim_summary = tables["dimension_summary"]
    top_blind = tables["top_blind"].head(15)
    rows_total = int(qc_df["rows"].sum())
    reviewers = int(qc_df.shape[0])
    blind_rows = int(molecule_summary["blind_id"].nunique())
    missing_cells = int(qc_df["missing_score_cells"].sum())
    invalid_decisions = int(qc_df["invalid_decision_rows"].sum())

    figure_lines = []
    for file_name, title in copied_figures:
        figure_lines.append(f"![{title}](assets/{file_name})")

    score_figs = [
        ("score_heatmap.png", "Anonymous reviewer score heatmap"),
        ("decision_dist.png", "Decision distribution"),
        ("dim_means.png", "Dimension means"),
        ("top_blind.png", "Top blind candidates"),
    ]
    score_figure_lines = [f"![{title}](assets/{file_name})" for file_name, title in score_figs]

    top_table = top_blind[
        [
            "rank_prelim",
            "blind_id",
            "structural_family",
            "formula",
            "practical_score",
            "consensus_score",
            "mean_overall",
            "mean_synthesis",
            "keep_count",
            "uncertain_count",
            "reject_count",
            "score_sd",
        ]
    ].copy()
    for col in ["practical_score", "consensus_score", "mean_overall", "mean_synthesis", "score_sd"]:
        top_table[col] = top_table[col].map(lambda x: f"{x:.2f}")

    solvent_table = solvent_df[
        ["label", "name", "HOMO_eV", "LUMO_eV", "gap_eV", "dipole_moment_debye", "imag_freq_count"]
    ].copy()

    lines = [
        "# LLM Virtual Screening Route Review",
        "",
        "## Purpose",
        "",
        "This document reports the main line of work - space expansion, the DFT property layer, five-model LLM virtual screening, and the blinded scoring packet - together with the results so far. The scoring analysis is still blinded: it shows no model identity, no original candidate ID, no internal LLM score or ranking field, and no reviewer identity.",
        "",
        "## The short answer",
        "",
        f"- The expansion has produced a 24,327-molecule PubChem-valid space, 23,505 of them from staged generation.",
        f"- 21,131 of the generated molecules carry complete opt/SP/ESP DFT labels and can be used for card-based LLM screening.",
        f"- Under a fixed v006 prompt, fixed random batches and fixed temperature, the five models produced 1,060/1,060 validated outputs, giving 8,227 deduplicated nominees.",
        f"- Each model's top200 went into commercial-availability pre-annotation, ending in 75 deduplicated molecules for blinded review.",
        f"- {reviewers} scoring CSVs received so far: {rows_total} score rows covering {blind_rows} blind IDs.",
        "",
        "## Approach",
        "",
        "1. Literature seed library: 822 seed molecules related to fluorinated electrolytes, mined from the literature and cleaned.",
        "2. Space representation: after comparing ECFP, GROVER and SMILES Transformer, the SMILES Transformer space is the primary one for generation and coverage analysis.",
        "3. Staged expansion: cluster-aware staged generation, RDKit rule filtering, PubChem validation, mapping back into the space and deduplicated selection produced 23,505 generated molecules, making a 24,327-molecule expanded space.",
        "4. DFT property layer: AutoDFT opt/SP/ESP calculations over the generated molecules, keeping those with complete DFT labels for the candidate cards.",
        "5. LLM virtual screening: a fixed v006 prompt and the same candidate cards; each of the five models screened 212 batches of 100 cards. Every output was validated against the JSON schema and checked for IDs, SMILES and duplicates.",
        "6. Commercial-availability weighting: each model's top200 is first annotated automatically with supplier evidence, then folded into the practical ranking at a weight of 0.10, so availability cannot outweigh the chemistry.",
        "7. Blinded packet: the five models' top20 lists contain 100 per-model records, which deduplicate to 75 blind IDs. Reviewers see the structure, the DFT summary, the 2D image and the scoring rubrics - not the model provenance and not the LLM scores.",
        "",
        "## Key figures",
        "",
        *figure_lines,
        "",
        "## Solvent benchmarks",
        "",
        "EC, DMC and EMC had their key properties re-extracted through the same AutoDFT route as the candidates, to give reviewers a reference for the electronic properties. EC has been replaced with a fresh rerun that has no imaginary frequencies.",
        "",
        markdown_table(solvent_table),
        "",
        "## Scoring QC",
        "",
        f"- Scoring files: {reviewers}",
        f"- Molecules covered: {blind_rows} blind IDs",
        f"- Missing score cells: {missing_cells}",
        f"- Invalid decision rows: {invalid_decisions}",
        "- Scores run 1-5; higher means a better fit as a follow-up experimental candidate.",
        "",
        "The reviewer-level summary and the full per-molecule aggregation are in `tables/`.",
        "",
        "## Scoring figures",
        "",
        *score_figure_lines,
        "",
        "## Current pre-screen result",
        "",
        "The table below is a preliminary blind-ID ranking over the scores received so far. The final candidates still need real procurement confirmation, and the model benchmark must wait until the scores are locked and only then unblinded.",
        "",
        markdown_table(top_table),
        "",
        "## Files in this packet",
        "",
        "- `review_markdown.md`: this report.",
        "- `blank_review_packet.html` provides an English scoring form for new reviewers with CSV export.",
        "- `tables/score_qc.csv`: completeness and format QC for the scoring files.",
        "- `tables/reviewer_summary.csv`: per-dimension means and decision totals, by anonymous reviewer.",
        "- `tables/molecule_score_summary.csv`: aggregated scores for the 75 blind IDs.",
        "- `tables/top_blind.csv`: the current preliminary top blind-ID table.",
        "- `assets/`: the workflow figure and the current scoring benchmark figures.",
        "",
        "## Next steps",
        "",
        "1. Keep collecting and then lock the expert scoring CSVs; rerun this packet with the same script as each arrives.",
        "2. Confirm real procurement for the top blind IDs by hand - suppliers, CAS, purity, price, lead time and shipping restrictions.",
        "3. Once the scores are locked, unblind with the private map and the model membership map, and benchmark the five LLMs.",
        "4. Later, reviewer-level grouping can be added without exposing identities, to see which kind of expert judgement each model comes closest to.",
        "",
        "## Reproduction details",
        "",
        f"- Packet ID: `{manifest.get('packet_id', 'unknown')}`",
        f"- Availability weight: `{manifest.get('availability_weight', 'unknown')}`",
        f"- Blind rows: `{manifest.get('blind_rows', blind_rows)}`",
        f"- Per-model shortlist rows before deduplication: `{manifest.get('per_model_rows', 'unknown')}`",
        "",
    ]
    (output_dir / "review_markdown.md").write_text("\n".join(lines), encoding="utf-8")

    readme = [
        "# Expert Review Package",
        "",
        "Open `review_markdown.md` first. The package is intentionally blinded:",
        "model identities, raw candidate IDs, LLM internal scoring fields, and reviewer expertise levels are not included.",
        "",
        "Use `blank_review_packet.html` to enter new scores.",
    ]
    (output_dir / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")


def write_markdown_clean(
    output_dir: Path,
    copied_figures: list[tuple[str, str]],
    tables: dict[str, pd.DataFrame],
    qc_df: pd.DataFrame,
    solvent_df: pd.DataFrame,
    manifest: dict,
) -> None:
    molecule_summary = tables["molecule_summary"]
    top_blind = tables["top_blind"].head(15)
    rows_total = int(qc_df["rows"].sum())
    reviewers = int(qc_df.shape[0])
    blind_rows = int(molecule_summary["blind_id"].nunique())
    missing_cells = int(qc_df["missing_score_cells"].sum())
    invalid_decisions = int(qc_df["invalid_decision_rows"].sum())

    figure_lines = [f"![{title}](assets/{file_name})" for file_name, title in copied_figures]
    score_figs = [
        ("score_heatmap.png", "Anonymous reviewer score heatmap"),
        ("decision_dist.png", "Decision distribution"),
        ("dim_means.png", "Dimension means"),
        ("top_blind.png", "Top blind candidates"),
    ]
    score_figure_lines = [f"![{title}](assets/{file_name})" for file_name, title in score_figs]

    top_table = top_blind[
        [
            "rank_prelim",
            "blind_id",
            "structural_family",
            "formula",
            "practical_score",
            "consensus_score",
            "mean_overall",
            "mean_synthesis",
            "keep_count",
            "uncertain_count",
            "reject_count",
            "score_sd",
        ]
    ].copy()
    for col in ["practical_score", "consensus_score", "mean_overall", "mean_synthesis", "score_sd"]:
        top_table[col] = top_table[col].map(lambda x: f"{x:.2f}")

    solvent_table = solvent_df[
        ["label", "name", "HOMO_eV", "LUMO_eV", "gap_eV", "dipole_moment_debye", "imag_freq_count"]
    ].copy()

    lines = [
        "# LLM Virtual Screening Route Review",
        "",
        "## Purpose",
        "",
        "This package summarizes the technical route from molecular-space expansion to the DFT-informed, five-model LLM virtual-screening workflow and the current blinded expert-review packet. The score analysis remains blinded: model identities, raw candidate IDs, LLM internal scoring/ranking fields, and reviewer expertise levels are not shown.",
        "",
        "## Executive Summary",
        "",
        "- The molecular-space expansion produced a 24,327-molecule PubChem-valid space, including 23,505 staged generated molecules.",
        "- Among generated molecules, 21,131 have complete opt/SP/ESP DFT labels and were eligible for card-based LLM screening.",
        "- The frozen v006 prompt was run on 212 fixed 100-card batches across five model tags; 1,060/1,060 model-batch outputs passed validation.",
        "- The validated LLM outputs produced 8,227 deduplicated nominees.",
        "- Each model contributed a top200 procurement pool before availability weighting; the blinded review packet contains 75 deduplicated blind IDs.",
        f"- Current score inputs: {reviewers} CSV exports, {rows_total} scored rows, covering {blind_rows} blind IDs.",
        "",
        "## Technical Route",
        "",
        "1. Literature seed library: 822 fluorinated-electrolyte-related seed molecules were mined, cleaned, and validated.",
        "2. Molecular-space representation: ECFP, GROVER, and SMILES Transformer representations were compared; the SMILES Transformer space was selected as the main working space for generation and coverage analysis.",
        "3. Staged expansion: cluster-aware staged generation, RDKit rule filters, PubChem validation, space mapping, and deduplicated selection produced 23,505 generated molecules and the 24,327-molecule expanded space.",
        "4. DFT property layer: generated molecules were processed through the AutoDFT opt/SP/ESP route; complete DFT-label rows were converted into candidate cards.",
        "5. LLM virtual screening: the frozen v006 prompt and identical candidate-card batches were used across five model tags. Outputs were validated for JSON schema, selected IDs, copied SMILES, duplicate IDs, and schema compatibility.",
        "6. Availability-weighted funnel: each model first contributed a top200 pool. Automated supplier evidence was then added with a conservative 0.10 weight, so procurement signals do not dominate chemical judgment.",
        "7. Blinded review packet: each model contributed top20 rows after availability weighting; cross-model duplicates were collapsed to 75 blind IDs. Reviewers see structures, DFT summaries, 2D images, and rubrics only.",
        "",
        "## Key Figures",
        "",
        *figure_lines,
        "",
        "## Solvent Baselines",
        "",
        "EC, DMC, and EMC were processed with the same AutoDFT property route used for the screened molecules. The EC baseline has been replaced by a fresh no-imaginary-frequency rerun.",
        "",
        markdown_table(solvent_table),
        "",
        "## Current Score QC",
        "",
        f"- Score CSV exports: {reviewers}",
        f"- Blind-ID coverage: {blind_rows}",
        f"- Missing score cells: {missing_cells}",
        f"- Invalid or blank decision rows: {invalid_decisions}",
        "- Score range: 1-5, where higher scores indicate higher experimental priority.",
        "",
        "Reviewer-level summaries and the complete molecule-level aggregation are in `tables/`.",
        "",
        "## Current Score Figures",
        "",
        *score_figure_lines,
        "",
        "## Preliminary Blind-ID Shortlist",
        "",
        "The table below is a preliminary ranking from the four current score exports. Final experimental candidates still require manual procurement confirmation and score-locking before any model unblinding or benchmark analysis.",
        "",
        markdown_table(top_table),
        "",
        "## Files In This Package",
        "",
        "- `review_markdown.md`: this route and score-summary report.",
        "- `blank_review_packet.html` provides the English scoring form for additional reviewers.",
        "- `tables/score_qc.csv`: score-export completeness and format QC.",
        "- `tables/reviewer_summary.csv`: anonymous reviewer-level score and decision summary.",
        "- `tables/molecule_score_summary.csv`: aggregated score table for all 75 blind IDs.",
        "- `tables/top_blind.csv`: preliminary top blind-ID table.",
        "- `assets/`: route figures and score-summary benchmark figures.",
        "",
        "## Recommended Next Steps",
        "",
        "1. Collect and lock additional expert score CSV exports, then rerun this package with the same script.",
        "2. Manually confirm real procurement for the top blind IDs, including domestic suppliers, CAS, purity, price, lead time, and shipping constraints.",
        "3. After scores are locked, use the private map and model-membership map to unblind and benchmark the five LLM model tags.",
        "4. Later, add anonymized reviewer-group labels to compare which model behavior aligns better with different reviewer groups.",
        "",
        "## Reproducibility",
        "",
        f"- Packet ID: `{manifest.get('packet_id', 'unknown')}`",
        f"- Availability weight: `{manifest.get('availability_weight', 'unknown')}`",
        f"- Blind rows: `{manifest.get('blind_rows', blind_rows)}`",
        f"- Per-model shortlist rows before deduplication: `{manifest.get('per_model_rows', 'unknown')}`",
        "",
    ]
    (output_dir / "review_markdown.md").write_text("\n".join(lines), encoding="utf-8")

    readme = [
        "# Expert Review Package",
        "",
        "Open `review_markdown.md` first. The package is intentionally blinded:",
        "model identities, raw candidate IDs, LLM internal scoring fields, and reviewer expertise levels are not included.",
        "",
        "Use `blank_review_packet.html` to enter new scores.",
    ]
    (output_dir / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")


def audit_expert_package(output_dir: Path) -> pd.DataFrame:
    rows = []
    for path in sorted(output_dir.rglob("*")):
        if path.suffix.lower() not in {".md", ".csv", ".html", ".json"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        text = re.sub(r"data:image/[^;]+;base64,[A-Za-z0-9+/=]+", "DATA_IMAGE_REMOVED", text)
        hits = []
        for pattern in FORBIDDEN_TEXT_PATTERNS:
            if re.search(pattern, text, flags=re.I):
                hits.append(pattern)
        rows.append({"file": str(path.relative_to(output_dir)), "forbidden_hits": ";".join(hits)})
    return pd.DataFrame(rows)


def build_package(args: argparse.Namespace) -> None:
    repo = args.repo_root.resolve()
    output_dir, assets, tables_dir = setup_output_dir(args.output_dir.resolve())

    long_df, qc_df = read_score_exports(args.score_dir.resolve())
    blind_packet = pd.read_csv(args.review_dir / "blind_packet_draft.csv")
    solvent_df = pd.read_csv(args.review_dir / "solvent_benchmarks.csv")
    manifest = get_json(args.review_dir / "manifest.json")

    tables = summarize_scores(long_df, blind_packet)
    rounded_export(qc_df, tables_dir / "score_qc.csv")
    rounded_export(tables["reviewer_summary"], tables_dir / "reviewer_summary.csv")
    rounded_export(tables["dimension_summary"], tables_dir / "dimension_summary.csv")
    rounded_export(tables["decision_summary"], tables_dir / "decision_summary.csv")
    rounded_export(tables["molecule_summary"], tables_dir / "molecule_score_summary.csv")
    rounded_export(tables["top_blind"], tables_dir / "top_blind.csv")
    if not tables["comments"].empty:
        tables["comments"].to_csv(tables_dir / "comments_anonymized.csv", index=False, encoding="utf-8-sig")

    copied_figures = copy_existing_figures(repo, assets)
    plot_score_figures(tables, assets)
    copy_blank_html(args.review_dir / "blind_packet_visual.html", output_dir / "blank_review_packet.html")
    write_markdown_clean(output_dir, copied_figures, tables, qc_df, solvent_df, manifest)

    audit_df = audit_expert_package(output_dir)
    audit_df.to_csv(tables_dir / "leakage_audit.csv", index=False, encoding="utf-8-sig")
    leaked = audit_df[audit_df["forbidden_hits"].astype(str).str.len() > 0]
    summary = {
        "output_dir": str(output_dir),
        "score_exports": int(qc_df.shape[0]),
        "score_rows": int(qc_df["rows"].sum()),
        "blind_rows": int(tables["molecule_summary"]["blind_id"].nunique()),
        "missing_score_cells": int(qc_df["missing_score_cells"].sum()),
        "invalid_decision_rows": int(qc_df["invalid_decision_rows"].sum()),
        "copied_route_figures": [name for name, _ in copied_figures],
        "leakage_files": leaked["file"].tolist(),
    }
    (output_dir / "manifest.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    if not leaked.empty:
        raise RuntimeError(f"Expert package leakage audit failed: {leaked.to_dict(orient='records')}")


def main() -> None:
    repo = repo_root_from_script()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=repo)
    parser.add_argument(
        "--score-dir", type=Path,
        default=repo / "LLM_Virtual_Screening/results/first_round/expert_review/scores",
    )
    parser.add_argument(
        "--review-dir",
        type=Path,
        default=repo / "LLM_Virtual_Screening" / "reports" / "review" / "li_v6_weighted_review_r1",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=repo / "LLM_Virtual_Screening" / "reports" / "expert_review" / "route_20260702",
    )
    args = parser.parse_args()
    build_package(args)


if __name__ == "__main__":
    main()
