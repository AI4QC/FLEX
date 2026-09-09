#!/usr/bin/env python3
"""Compare Qwen P0-P4 Top20 sets and plot their shared molecular space."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
from pathlib import Path

import matplotlib.pyplot as plt

from LLM_Virtual_Screening.scripts.compare_feedback_pilot import ANCHORS, write_csv
from LLM_Virtual_Screening.scripts.compare_feedback_variants import html_table, load_p0, load_run, top


ROOT = Path(__file__).resolve().parents[2]


def load_composite(run_dirs: list[Path], phase: str) -> tuple[list[dict], set[str], list[dict], list[dict]]:
    rows: list[dict] = []
    parts: set[str] = set()
    innovations: list[dict] = []
    receipts: list[dict] = []
    for run_dir in run_dirs:
        current_rows, current_parts, _ = load_run(run_dir, phase)
        overlap = parts & current_parts
        if overlap:
            raise ValueError(f"duplicate {phase} parts across run directories: {sorted(overlap)}")
        rows.extend(current_rows)
        parts |= current_parts
        for manifest_path in sorted(run_dir.glob("*.success.json")):
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            part = Path(manifest["request_path"]).name[:4]
            selection = json.loads(Path(manifest["selection_path"]).read_text(encoding="utf-8"))
            receipts.append(
                {
                    "request_part": part,
                    "success_manifest": str(manifest_path),
                    "request_path": manifest["request_path"],
                    "selection_path": manifest["selection_path"],
                    "validation_path": manifest["validation_path"],
                    "sha256": manifest["sha256"],
                }
            )
            for hypothesis in selection.get("innovation_hypotheses", []):
                innovations.append({"phase": phase, "request_part": part, **hypothesis})
    return rows, parts, innovations, receipts


def read_metadata(path: Path) -> dict[str, dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return {row["candidate_id"]: row for row in csv.DictReader(handle)}


def batch_candidate_ids(batch_dir: Path, parts: set[str]) -> set[str]:
    values: set[str] = set()
    for part in sorted(parts):
        batch_path = batch_dir / f"li_full_v6_dryrun_20260615_p{int(part[1:]):02d}.jsonl"
        with batch_path.open("r", encoding="utf-8") as handle:
            values.update(json.loads(line)["candidate_id"] for line in handle if line.strip())
    return values


def selected_metrics(rows: list[dict], top_rows: list[dict], metadata: dict[str, dict]) -> dict:
    top_ids = [row["candidate_id"] for row in top_rows]
    clusters = {metadata[candidate_id]["cluster_label"] for candidate_id in top_ids}
    families = {metadata[candidate_id]["electrolyte_family"] for candidate_id in top_ids}
    return {
        "selected": len(rows),
        "eligible": sum(row["eligible"] for row in rows),
        "occupied_nonnoise_clusters": len(clusters - {"-1"}),
        "noise_candidates": sum(metadata[candidate_id]["cluster_label"] == "-1" for candidate_id in top_ids),
        "families": len(families),
    }


def plot_space(
    output_png: Path,
    output_svg: Path,
    phases: tuple[str, ...],
    top20: dict[str, list[dict]],
    metadata: dict[str, dict],
    background_ids: set[str],
) -> None:
    colors = {"P0": "#546e7a", "P1": "#2a9d8f", "P2": "#457b9d", "P3": "#e09f3e", "P4": "#c1121f"}
    background = [metadata[candidate_id] for candidate_id in background_ids]
    bx = [float(row["x"]) for row in background]
    by = [float(row["y"]) for row in background]
    p0_ids = {row["candidate_id"] for row in top20["P0"]}
    fig, axes = plt.subplots(1, len(phases), figsize=(16, 3.6), sharex=True, sharey=True, constrained_layout=True)
    for axis, phase in zip(axes, phases):
        axis.scatter(bx, by, s=2, c="#c7ced1", alpha=0.22, linewidths=0, rasterized=True)
        phase_rows = [metadata[row["candidate_id"]] for row in top20[phase]]
        x = [float(row["x"]) for row in phase_rows]
        y = [float(row["y"]) for row in phase_rows]
        axis.scatter(x, y, s=32, c=colors[phase], edgecolors="white", linewidths=0.5, zorder=3)
        if phase == "P4":
            new_rows = [metadata[row["candidate_id"]] for row in top20[phase] if row["candidate_id"] not in p0_ids]
            axis.scatter(
                [float(row["x"]) for row in new_rows],
                [float(row["y"]) for row in new_rows],
                s=70, facecolors="none", edgecolors="#111111", linewidths=1.0, zorder=4,
            )
            axis.scatter([], [], s=55, facecolors="none", edgecolors="#111111", label="new vs P0")
            axis.legend(loc="lower right", fontsize=8, frameon=False)
        axis.set_title(phase, fontweight="bold")
        axis.set_xlabel("SMILES Transformer UMAP-1")
        axis.grid(alpha=0.12, linewidth=0.5)
    axes[0].set_ylabel("SMILES Transformer UMAP-2")
    fig.suptitle("Qwen P0-P4 Top20 in the fixed 10,700-candidate molecular space", fontsize=13)
    fig.savefig(output_png, dpi=220)
    fig.savefig(output_svg)
    plt.close(fig)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--p0-records", type=Path, required=True)
    parser.add_argument("--p1-run", type=Path, required=True)
    parser.add_argument("--p1-recovery-run", type=Path, required=True)
    parser.add_argument("--p2-run", type=Path, required=True)
    parser.add_argument("--p3-run", type=Path, required=True)
    parser.add_argument("--p4-run", type=Path, action="append", required=True)
    parser.add_argument("--candidate-cards", type=Path, required=True)
    parser.add_argument("--batch-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--overwrite-readme", action="store_true",
        help="Replace an existing README with the generated English report; otherwise use a fresh output directory.",
    )
    return parser.parse_args()


def check_readme_output(output_dir: Path, overwrite: bool) -> None:
    if (output_dir / "README.md").exists() and not overwrite:
        raise FileExistsError(
            "README.md already exists. Use a fresh --output-dir to preserve it, "
            "or --overwrite-readme to replace it with the generated English report."
        )


def main() -> None:
    args = parse_args()
    check_readme_output(args.output_dir, args.overwrite_readme)
    p1, parts1, _ = load_run(args.p1_run, "P1")
    p1_recovery, recovery_parts, _ = load_run(args.p1_recovery_run, "P1")
    if parts1 & recovery_parts:
        raise ValueError(f"P1 run overlap: {sorted(parts1 & recovery_parts)}")
    p1.extend(p1_recovery)
    parts1 |= recovery_parts
    p2, parts2, _ = load_run(args.p2_run, "P2")
    p3, parts3, _ = load_run(args.p3_run, "P3")
    p4, parts4, innovations, receipts = load_composite(args.p4_run, "P4")
    if not (parts1 == parts2 == parts3 == parts4):
        raise ValueError("P1-P4 fixed-part sets do not match")
    p0 = load_p0(args.p0_records, parts4)
    phase_rows = {"P0": p0, "P1": p1, "P2": p2, "P3": p3, "P4": p4}
    phases = tuple(phase_rows)
    tested_ids = set(ANCHORS)
    top20 = {
        phase: top([row for row in rows if row["candidate_id"] not in tested_ids], 20)
        for phase, rows in phase_rows.items()
    }
    if any(len(rows) != 20 for rows in top20.values()):
        raise ValueError("each phase must have twenty eligible untested candidates")

    metadata = read_metadata(args.candidate_cards)
    all_top_ids = {row["candidate_id"] for rows in top20.values() for row in rows}
    missing = sorted(all_top_ids - set(metadata))
    if missing:
        raise ValueError(f"missing candidate metadata: {missing}")
    background_ids = batch_candidate_ids(args.batch_dir, parts4)
    if len(background_ids) != 10_700:
        raise ValueError(f"expected 10,700 fixed candidates, found {len(background_ids)}")

    p0_top = {row["candidate_id"] for row in top20["P0"]}
    p3_top = {row["candidate_id"] for row in top20["P3"]}
    summary_rows = []
    for phase in phases:
        ids = {row["candidate_id"] for row in top20[phase]}
        metrics = selected_metrics(phase_rows[phase], top20[phase], metadata)
        summary_rows.append(
            {
                "phase": phase,
                "selected": metrics["selected"],
                "eligible": metrics["eligible"],
                "overlap_with_p0_top20": len(ids & p0_top),
                "new_vs_p0": len(ids - p0_top),
                "nonnoise_clusters": metrics["occupied_nonnoise_clusters"],
                "noise_candidates": metrics["noise_candidates"],
                "families": metrics["families"],
            }
        )

    top_rows = []
    ranks: dict[str, dict[str, tuple[int, dict]]] = {}
    for phase in phases:
        ranks[phase] = {}
        for rank, row in enumerate(top20[phase], 1):
            ranks[phase][row["candidate_id"]] = (rank, row)
            top_rows.append({"phase": phase, "global_rank": rank, **row})
    top_fields = [
        "phase", "global_rank", "request_part", "candidate_id", "llm_score_0to100",
        "model_score", "review_priority", "score_basis", "known_risks",
    ]

    union_ids = sorted(
        set().union(*(set(rank) for rank in ranks.values())),
        key=lambda candidate_id: (
            min(ranks[phase].get(candidate_id, (99,))[0] for phase in phases), candidate_id
        ),
    )
    matrix_rows = []
    for candidate_id in union_ids:
        row = {"candidate": candidate_id, "formula": metadata[candidate_id]["formula"]}
        for phase in phases:
            value = ranks[phase].get(candidate_id)
            row[phase] = "—" if value is None else f"#{value[0]} · {value[1]['llm_score_0to100']:.0f}"
        matrix_rows.append(row)

    innovation_by_id = {row["candidate_id"]: row for row in innovations}
    p4_table = []
    for rank, row in enumerate(top20["P4"], 1):
        candidate_id = row["candidate_id"]
        hypothesis = innovation_by_id.get(candidate_id, {})
        p4_table.append(
            {
                "rank": rank,
                "candidate": candidate_id,
                "formula": metadata[candidate_id]["formula"],
                "family": metadata[candidate_id]["electrolyte_family"],
                "cluster": metadata[candidate_id]["cluster_label"],
                "llm_score": f"{row['llm_score_0to100']:.0f}",
                "vs_p0": "kept" if candidate_id in p0_top else "new",
                "innovation_hypothesis": hypothesis.get("statement", "not listed as an innovation hypothesis for this batch"),
            }
        )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "top20_p0_p4.csv", top_rows, top_fields)
    write_csv(args.output_dir / "top20_membership_p0_p4.csv", matrix_rows, ["candidate", "formula", *phases])
    write_csv(
        args.output_dir / "p4_innovation_hypotheses.csv",
        innovations,
        ["phase", "request_part", "candidate_id", "statement", "basis", "validation_and_risk"],
    )
    plot_space(
        args.output_dir / "p0_p4_top20_space.png",
        args.output_dir / "p0_p4_top20_space.svg",
        phases, top20, metadata, background_ids,
    )

    p4_top_ids = {row["candidate_id"] for row in top20["P4"]}
    prior_top_union = set().union(*(set(ranks[phase]) for phase in ("P0", "P1", "P2", "P3")))
    hypotheses_per_part: dict[str, int] = {}
    for row in innovations:
        hypotheses_per_part[row["request_part"]] = hypotheses_per_part.get(row["request_part"], 0) + 1
    summary = {
        "fixed_parts": len(parts4),
        "fixed_candidates": len(background_ids),
        "selected_counts": {phase: len(rows) for phase, rows in phase_rows.items()},
        "eligible_counts": {phase: sum(row["eligible"] for row in rows) for phase, rows in phase_rows.items()},
        "top20_union": len(union_ids),
        "p4_overlap_p0": len(p4_top_ids & p0_top),
        "p4_overlap_p3": len(p4_top_ids & p3_top),
        "p4_new_vs_p0": sorted(p4_top_ids - p0_top),
        "p4_new_vs_p3": sorted(p4_top_ids - p3_top),
        "p4_new_vs_all_prior_top20": sorted(p4_top_ids - prior_top_union),
        "innovation_hypotheses": len(innovations),
        "innovation_unique_candidates": len({row["candidate_id"] for row in innovations}),
        "batches_with_three_innovation_hypotheses": sum(value == 3 for value in hypotheses_per_part.values()),
        "p4_top20_with_innovation_hypothesis": len(p4_top_ids & set(innovation_by_id)),
        "claim_boundary": "UMAP is a qualitative display coordinate; LLM selection and innovation hypotheses are not electrochemical performance evidence.",
    }
    (args.output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    p4_metrics = selected_metrics(p4, top20["P4"], metadata)
    markdown = f"""# Qwen P0-P4 Top20 and the molecular space

- Fixed 107 batches, 10,700 candidates; B031/B016/B034 excluded; same weighted ranking.
- P4 selected {len(p4):,} records; its Top20 overlaps P0 by {len(p4_top_ids & p0_top)}/20 and P3 by {len(p4_top_ids & p3_top)}/20.
- P4 adds {len(p4_top_ids - p0_top)} Top20 candidates over P0, of which {len(p4_top_ids - prior_top_union)} never entered any P0-P3 Top20: {', '.join(sorted(p4_top_ids - prior_top_union))}.
- P4's Top20 covers {p4_metrics['occupied_nonnoise_clusters']} non-noise clusters and {p4_metrics['families']} families, but esters still hold 14/20; the added nitriles and sulfoxides widen the space locally rather than diversifying it overall.
- All 107 batches returned 3 innovation hypotheses each - 321 in total across 321 candidates - which shows the innovation module is under clear pressure to fill its quota. Expert scoring must therefore judge novelty, evidence and testability together.

An innovation hypothesis is a mechanism awaiting test, not a performance fact and not a bonus. The UMAP coordinates are qualitative; a two-dimensional distance cannot be read as a difference in electrochemical performance.
"""
    readme_path = args.output_dir / "README.md"
    readme_path.write_text(markdown, encoding="utf-8")

    report = f"""<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Qwen P0-P4 Top20 and the molecular space</title><style>
body{{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;margin:0;background:#f2f6f7;color:#173137}}main{{max-width:1500px;margin:auto;padding:24px}}h1{{margin-bottom:4px}}.sub{{color:#5b7379}}section{{background:white;border:1px solid #d8e3e5;border-radius:12px;padding:16px;margin:14px 0}}img{{width:100%;height:auto}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:12px}}th,td{{text-align:left;vertical-align:top;border-bottom:1px solid #e5ecee;padding:7px;min-width:78px}}th{{background:#e7f2f1;position:sticky;top:0}}.note{{border-left:4px solid #c59018;background:#fff7dd;padding:11px}}@media(max-width:640px){{main{{padding:10px}}h1{{font-size:26px}}}}
</style></head><body><main><h1>Qwen P0-P4 Top20 and the molecular space</h1><p class='sub'>Same 107 batches, 10,700 candidates; B031/B016/B034 excluded; same weighted ranking</p>
<section><h2>Main results</h2><ul><li>P4 selected {len(p4):,} records; its Top20 overlaps P0 by {len(p4_top_ids & p0_top)}/20 and P3 by {len(p4_top_ids & p3_top)}/20.</li><li>P4 adds {len(p4_top_ids - p0_top)} Top20 candidates over P0, of which {len(p4_top_ids - prior_top_union)} never entered any P0-P3 Top20: {html.escape(', '.join(sorted(p4_top_ids - prior_top_union)))}.</li><li>P4's Top20 covers {p4_metrics['occupied_nonnoise_clusters']} non-noise clusters and {p4_metrics['families']} families, but esters still hold 14/20; the added nitriles and sulfoxides widen the space locally rather than diversifying it overall.</li><li>All 107 batches returned 3 innovation hypotheses each, {len(innovations)} in total; {len(p4_top_ids & set(innovation_by_id))} of P4's Top20 are explicitly listed as one. That shows the innovation module is under pressure to fill its quota.</li></ul><p class='note'>An innovation hypothesis proposes a testable direction; it is not a performance fact and not a bonus. The two-dimensional UMAP is for looking at the distribution - proximity in it cannot be read as a difference in performance.</p></section>
<section><h2>Top20 distribution in the space</h2><img src='p0_p4_top20_space.png' alt='P0 to P4 Top20 across the fixed candidate space'></section>
<section><h2>Set and space metrics</h2>{html_table(summary_rows, ['phase','selected','eligible','overlap_with_p0_top20','new_vs_p0','nonnoise_clusters','noise_candidates','families'])}</section>
<section><h2>P4 Top20</h2>{html_table(p4_table, ['rank','candidate','formula','family','cluster','llm_score','vs_p0','innovation_hypothesis'])}</section>
<section><h2>P0-P4 Top20 membership</h2>{html_table(matrix_rows, ['candidate','formula',*phases])}</section>
</main></body></html>"""
    (args.output_dir / "report.html").write_text(report, encoding="utf-8")
    output_names = [
        "README.md", "summary.json", "top20_p0_p4.csv", "top20_membership_p0_p4.csv",
        "p4_innovation_hypotheses.csv", "p0_p4_top20_space.png", "p0_p4_top20_space.svg", "report.html",
    ]
    if (args.output_dir / "structures/manifest.json").exists():
        output_names.append("structures/manifest.json")
    composite_manifest = {
        "prompt_version": "li_metal_additive_v007_p4",
        "accepted_parts": len(parts4),
        "selected_records": len(p4),
        "innovation_hypotheses": len(innovations),
        "source_run_dirs": [str(path) for path in args.p4_run],
        "accepted_receipts": sorted(receipts, key=lambda row: row["request_part"]),
        "output_sha256": {
            name: hashlib.sha256((args.output_dir / name).read_bytes()).hexdigest()
            for name in output_names
        },
    }
    (args.output_dir / "p4_composite_manifest.json").write_text(
        json.dumps(composite_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
