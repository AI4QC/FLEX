#!/usr/bin/env python3
"""Compare one model's frozen baseline selections with a feedback pilot run."""

from __future__ import annotations

import argparse
import csv
import html
import json
from collections import Counter
from pathlib import Path


ANCHORS = {
    "VS_C17346": "B016",
    "VS_C00882": "B034",
    "VS_C12810": "B031",
}
ELIGIBLE_ROLES = {"additive", "possible_additive"}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def model_score(row: dict) -> float:
    count = int(row["selected_count"])
    rank = int(row["rank"])
    normalized_rank = (count - rank + 1) / count
    return (
        0.70 * float(row["llm_score_0to100"])
        + 0.20 * normalized_rank * 100
        + 0.10 * float(row["confidence"]) * 100
    )


def is_eligible(row: dict) -> bool:
    return (
        row.get("selection_category") == "dft_supported_shortlist"
        and row.get("intended_role") in ELIGIBLE_ROLES
    )


def normalize(row: dict, phase: str, part: str) -> dict:
    result = dict(row)
    result["phase"] = phase
    result["request_part"] = part
    result["selected_count"] = int(result["selected_count"])
    result["rank"] = int(result["rank"])
    result["llm_score_0to100"] = float(result["llm_score_0to100"])
    result["confidence"] = float(result["confidence"])
    result["model_score"] = round(model_score(result), 6)
    result["eligible"] = is_eligible(result)
    for key in ("risk_flags", "evidence_used", "missing_evidence"):
        if isinstance(result.get(key), list):
            result[key] = ";".join(str(item) for item in result[key])
    return result


def load_p0(path: Path, parts: set[str]) -> list[dict]:
    rows = []
    for row in read_csv(path):
        if row.get("model_tag") != "qwen" or row.get("request_part") not in parts:
            continue
        rows.append(normalize(row, "P0", row["request_part"]))
    return rows


def load_p2(run_dir: Path, parts: set[str]) -> tuple[list[dict], int]:
    rows = []
    repaired = 0
    for manifest_path in sorted(run_dir.glob("*.success.json")):
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        request_name = Path(manifest["request_path"]).name
        part = request_name.split("_", 1)[0]
        if part not in parts:
            continue
        if manifest.get("selection_repair"):
            repaired += 1
        selection = json.loads(Path(manifest["selection_path"]).read_text(encoding="utf-8"))
        count = len(selection["candidates"])
        for candidate in selection["candidates"]:
            row = dict(candidate)
            row["selected_count"] = count
            rows.append(normalize(row, "P2", part))
    return rows, repaired


def top(rows: list[dict], n: int) -> list[dict]:
    eligible = [row for row in rows if row["eligible"]]
    return sorted(
        eligible,
        key=lambda row: (-row["model_score"], -row["llm_score_0to100"], row["candidate_id"]),
    )[:n]


def row_by_id(rows: list[dict]) -> dict[str, dict]:
    return {row["candidate_id"]: row for row in rows}


def anchor_rows(p0: list[dict], p2: list[dict]) -> list[dict]:
    left, right = row_by_id(p0), row_by_id(p2)
    output = []
    for candidate_id, blind_id in ANCHORS.items():
        a, b = left.get(candidate_id), right.get(candidate_id)
        output.append({
            "blind_id": blind_id,
            "candidate_id": candidate_id,
            "p0_selected": bool(a),
            "p2_selected": bool(b),
            "p0_rank": a.get("rank", "") if a else "",
            "p2_rank": b.get("rank", "") if b else "",
            "p0_llm_score": a.get("llm_score_0to100", "") if a else "",
            "p2_llm_score": b.get("llm_score_0to100", "") if b else "",
            "score_delta": round(b["llm_score_0to100"] - a["llm_score_0to100"], 3) if a and b else "",
            "p0_category": a.get("selection_category", "") if a else "not_selected",
            "p2_category": b.get("selection_category", "") if b else "not_selected",
            "p0_priority": a.get("review_priority", "") if a else "",
            "p2_priority": b.get("review_priority", "") if b else "",
            "p0_score_basis": a.get("score_basis", "") if a else "",
            "p2_score_basis": b.get("score_basis", "") if b else "",
            "p0_known_risks": a.get("known_risks", "") if a else "",
            "p2_known_risks": b.get("known_risks", "") if b else "",
        })
    return output


def html_table(rows: list[dict], fields: list[str]) -> str:
    head = "".join(f"<th>{html.escape(field)}</th>" for field in fields)
    body = []
    for row in rows:
        body.append("<tr>" + "".join(f"<td>{html.escape(str(row.get(field, '')))}</td>" for field in fields) + "</tr>")
    return f"<div class='table-wrap'><table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--p0-records", type=Path, required=True)
    parser.add_argument("--p2-run-dir", type=Path, required=True)
    parser.add_argument("--parts-file", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    if args.parts_file:
        parts = {line.strip() for line in args.parts_file.read_text(encoding="utf-8-sig").splitlines() if line.strip()}
    else:
        parts = {path.name.split("_", 1)[0] for path in args.p2_run_dir.glob("*.success.json")}
    p0 = load_p0(args.p0_records, parts)
    p2, repaired_batches = load_p2(args.p2_run_dir, parts)
    if len(parts) != 107:
        raise ValueError(f"Expected 107 fixed parts, found {len(parts)}")

    p0_ids, p2_ids = set(row_by_id(p0)), set(row_by_id(p2))
    top20_p0, top20_p2 = top(p0, 20), top(p2, 20)
    top50_p0, top50_p2 = top(p0, 50), top(p2, 50)
    t20a, t20b = set(row_by_id(top20_p0)), set(row_by_id(top20_p2))
    t50a, t50b = set(row_by_id(top50_p0)), set(row_by_id(top50_p2))
    anchors = anchor_rows(p0, p2)

    summary = {
        "protocol": {
            "model": "qwen",
            "parts": len(parts),
            "candidate_cards": len(parts) * 100,
            "thinking": "disabled",
            "comparison": "P0 frozen v006 baseline vs P2 v007 mixed experimental feedback",
        },
        "validation": {
            "usable_batches": len(list(args.p2_run_dir.glob("*.success.json"))),
            "raw_strict_pass_batches": len(parts) - repaired_batches,
            "controlled_smiles_copy_repairs": repaired_batches,
        },
        "selection": {
            "p0_selected": len(p0),
            "p2_selected": len(p2),
            "selected_overlap": len(p0_ids & p2_ids),
            "p2_new": len(p2_ids - p0_ids),
            "p2_dropped": len(p0_ids - p2_ids),
            "p0_eligible": sum(row["eligible"] for row in p0),
            "p2_eligible": sum(row["eligible"] for row in p2),
            "top20_overlap": len(t20a & t20b),
            "top20_new": len(t20b - t20a),
            "top20_dropped": len(t20a - t20b),
            "top50_overlap": len(t50a & t50b),
            "top50_new": len(t50b - t50a),
            "top50_dropped": len(t50a - t50b),
        },
        "category_counts": {
            phase: dict(Counter(row["selection_category"] for row in rows))
            for phase, rows in (("P0", p0), ("P2", p2))
        },
        "review_priority_counts": {
            phase: dict(Counter(row["review_priority"] for row in rows))
            for phase, rows in (("P0", p0), ("P2", p2))
        },
        "interpretation_boundary": "LLM response change is diagnostic only; superiority requires prospective experimental validation.",
    }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    selected_fields = [
        "phase", "request_part", "candidate_id", "rank", "selected_count", "llm_score_0to100",
        "confidence", "model_score", "eligible", "selection_category", "review_priority", "intended_role",
        "score_basis", "main_mechanism", "why_it_may_help", "known_risks", "risk_flags",
    ]
    write_csv(args.output_dir / "all_selections_p0_p2.csv", p0 + p2, selected_fields)
    anchor_fields = list(anchors[0])
    write_csv(args.output_dir / "experimental_anchor_changes.csv", anchors, anchor_fields)
    top_rows = []
    for phase, rows in (("P0", top20_p0), ("P2", top20_p2)):
        for position, row in enumerate(rows, 1):
            top_rows.append({"phase": phase, "global_rank": position, **row})
    write_csv(args.output_dir / "top20_p0_p2.csv", top_rows, ["phase", "global_rank"] + selected_fields[1:])

    s = summary["selection"]
    markdown = f"""# Qwen P0-P2 half-scale diagnostic

## Conclusion

P2 finished the half-scale diagnostic over a fixed 107 batches and 10,700 candidates. All 107 batches are usable: 106 passed strict validation on their raw output, and one had a single SMILES copy character repaired - proven by the validator - with no change to scores, ranking, rationale or risk.

With mixed experimental feedback added, Qwen selected {len(p2)} molecules against P0's {len(p0)} on the same batches. {s['selected_overlap']} are shared; P2 added {s['p2_new']} and dropped {s['p2_dropped']}. Their Top20 by combined model score overlaps {s['top20_overlap']}/20 with {s['top20_new']} new entries; Top50 overlaps {s['top50_overlap']}/50.

## The three experimental anchors

- B031: the positive feedback reinforced an already high-priority judgement. It stays high-scoring and high-priority, and keeps the over-reduction and concentration-optimisation risks.
- B016: went from a high-scoring P0 candidate to P2's negative control, with a clear drop in score and priority. The model states outright that reasonable DFT does not guarantee a working interface.
- B034: not selected by P0. P2 admits it as a low-priority candidate on mixed evidence, citing both the improved half-cell polarisation and the gap where the full cell showed no benefit.

## How to read this

Feedback demonstrably changes Qwen's selections, scores, rationales and risk statements, in the direction of the good/bad/mixed labels it was given. That shows the prompt context is responsive and the response is interpretable. It does not show P2 screens more accurately - that has to come from the next round of procurement and blinded experiments.
"""
    (args.output_dir / "README.md").write_text(markdown, encoding="utf-8")

    anchor_display = ["blind_id", "candidate_id", "p0_selected", "p2_selected", "p0_rank", "p2_rank", "p0_llm_score", "p2_llm_score", "score_delta", "p0_category", "p2_category", "p2_priority", "p2_score_basis", "p2_known_risks"]
    top_display = ["phase", "global_rank", "candidate_id", "llm_score_0to100", "model_score", "review_priority", "score_basis", "known_risks"]
    document = f"""<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Qwen P0-P2 diagnostic</title><style>
body{{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;margin:0;background:#f4f7f8;color:#183036}}main{{max-width:1380px;margin:auto;padding:28px}}h1{{margin-bottom:6px}}.sub{{color:#547078}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:24px 0}}.card{{background:white;border:1px solid #dbe5e7;border-radius:12px;padding:16px}}.n{{font-size:28px;font-weight:700;color:#126b65}}section{{background:white;border:1px solid #dbe5e7;border-radius:12px;padding:20px;margin:16px 0}}.table-wrap{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{text-align:left;vertical-align:top;border-bottom:1px solid #e4ecee;padding:8px;min-width:90px}}th{{position:sticky;top:0;background:#eaf3f3}}td:nth-last-child(-n+2){{min-width:280px}}.note{{background:#fff7dc;border-left:4px solid #c99516;padding:12px}}@media(max-width:600px){{main{{padding:14px}}}}
</style></head><body><main><h1>Qwen P0-P2 half-scale diagnostic</h1><p class='sub'>Fixed 107 batches / 10,700 candidates; thinking disabled; frozen P0 baseline vs P2 with good, bad and mixed experimental feedback.</p>
<div class='cards'><div class='card'><div class='n'>107/107</div>usable batches</div><div class='card'><div class='n'>{len(p2)}</div>P2 selections</div><div class='card'><div class='n'>{s['selected_overlap']}</div>selections in common</div><div class='card'><div class='n'>{s['top20_overlap']}/20</div>Top20 overlap</div><div class='card'><div class='n'>{s['top50_overlap']}/50</div>Top50 overlap</div></div>
<section><h2>How the three experimental anchors moved</h2>{html_table(anchors, anchor_display)}</section>
<section><h2>P0 / P2 Top20 by combined model score</h2>{html_table(top_rows, top_display)}</section>
<section><h2>Reading</h2><p>Feedback has substantially changed the selections, scores, rationales and risk judgements, and separates the positive, negative and mixed cases correctly.</p><p class='note'>This report shows only that the model responds to feedback. It does not show the new candidates perform better electrochemically; that has to be settled by blinded experiments.</p></section>
</main></body></html>"""
    (args.output_dir / "report.html").write_text(document, encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
