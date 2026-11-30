#!/usr/bin/env python3
"""Build a compact P0/P1/P2/P3 Qwen feedback-pilot comparison."""

from __future__ import annotations

import argparse
import csv
import html
import json
from collections import Counter
from pathlib import Path

from LLM_Virtual_Screening.scripts.compare_feedback_pilot import ANCHORS, is_eligible, model_score, read_csv, write_csv


DEFAULT_CANDIDATE_CARDS = Path(__file__).resolve().parents[1] / "data/candidate_pool/candidate_cards_v004.csv"


def normalize(row: dict, phase: str, part: str) -> dict:
    result = dict(row)
    result.update(phase=phase, request_part=part)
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
    return [
        normalize(row, "P0", row["request_part"])
        for row in read_csv(path)
        if row.get("model_tag") == "qwen" and row.get("request_part") in parts
    ]


def load_run(run_dir: Path, phase: str) -> tuple[list[dict], set[str], int]:
    rows, parts, repaired = [], set(), 0
    for manifest_path in sorted(run_dir.glob("*.success.json")):
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        part = Path(manifest["request_path"]).name.split("_", 1)[0]
        parts.add(part)
        repaired += int(bool(manifest.get("selection_repair")))
        selection = json.loads(Path(manifest["selection_path"]).read_text(encoding="utf-8"))
        count = len(selection["candidates"])
        for candidate in selection["candidates"]:
            row = dict(candidate)
            row["selected_count"] = count
            rows.append(normalize(row, phase, part))
    return rows, parts, repaired


def top(rows: list[dict], n: int) -> list[dict]:
    return sorted(
        (row for row in rows if row["eligible"]),
        key=lambda row: (-row["model_score"], -row["llm_score_0to100"], row["candidate_id"]),
    )[:n]


def ids(rows: list[dict]) -> set[str]:
    return {row["candidate_id"] for row in rows}


def token_usage(run_dir: Path) -> dict:
    values = []
    for path in run_dir.glob("*.raw_response.json"):
        usage = json.loads(path.read_text(encoding="utf-8")).get("usage", {})
        if usage.get("total_tokens") is not None:
            values.append(usage)
    return {
        "usage_available": bool(values),
        "responses_with_usage": len(values),
        "prompt_tokens": sum(int(row.get("prompt_tokens", 0) or 0) for row in values),
        "completion_tokens": sum(int(row.get("completion_tokens", 0) or 0) for row in values),
        "total_tokens": sum(int(row.get("total_tokens", 0) or 0) for row in values),
        "reasoning_tokens": sum(int((row.get("completion_tokens_details") or {}).get("reasoning_tokens", 0) or 0) for row in values),
    }


def add_usage(*reports: dict) -> dict:
    keys = ("responses_with_usage", "prompt_tokens", "completion_tokens", "total_tokens", "reasoning_tokens")
    totals = {key: sum(int(report.get(key, 0) or 0) for report in reports) for key in keys}
    return {"usage_available": all(report.get("usage_available", False) for report in reports), **totals}


def classify_failures(validation_dir: Path) -> dict:
    counts = Counter()
    for path in validation_dir.glob("*.validation.json"):
        report = json.loads(path.read_text(encoding="utf-8"))
        if report.get("valid"):
            continue
        text = " ".join(report.get("errors", []))
        if "candidate_id not in supplied batch" in text:
            counts["feedback_anchor_leakage"] += 1
        elif "SMILES mismatch" in text:
            counts["smiles_copy_error"] += 1
        elif "self_check" in text:
            counts["missing_self_check"] += 1
        elif "missing keys" in text or "extra keys" in text:
            counts["schema_key_error"] += 1
        else:
            counts["other"] += 1
    return dict(counts)


def html_table(rows: list[dict], fields: list[str]) -> str:
    head = "".join(f"<th>{html.escape(field)}</th>" for field in fields)
    body = "".join(
        "<tr>" + "".join(f"<td>{html.escape(str(row.get(field, '')))}</td>" for field in fields) + "</tr>"
        for row in rows
    )
    return f"<div class='scroll'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--p0-records", type=Path, required=True)
    parser.add_argument("--p1-run", type=Path, required=True)
    parser.add_argument("--p1-recovery-run", type=Path, required=True)
    parser.add_argument("--p1-validation", type=Path, required=True)
    parser.add_argument("--p1-retry-audit", type=Path, required=True)
    parser.add_argument("--p2-run", type=Path, required=True)
    parser.add_argument("--p3-run", type=Path, required=True)
    parser.add_argument("--p3-validation", type=Path, required=True)
    parser.add_argument("--p3-retry-audit", type=Path, required=True)
    parser.add_argument("--candidate-cards", type=Path, default=DEFAULT_CANDIDATE_CARDS)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    p1, parts1, repaired1 = load_run(args.p1_run, "P1")
    p1_recovery, recovery_parts, repaired1_recovery = load_run(args.p1_recovery_run, "P1")
    if parts1 & recovery_parts:
        raise ValueError(f"P1 original and recovery success parts overlap: {sorted(parts1 & recovery_parts)}")
    p1.extend(p1_recovery)
    parts1 |= recovery_parts
    repaired1 += repaired1_recovery
    p2, parts2, repaired2 = load_run(args.p2_run, "P2")
    p3, parts3, repaired3 = load_run(args.p3_run, "P3")
    all_parts = parts2 | parts3
    p0 = load_p0(args.p0_records, all_parts)
    shared = parts1 & parts2 & parts3
    phase_rows = {"P0": p0, "P1": p1, "P2": p2, "P3": p3}
    shared_rows = {phase: [row for row in rows if row["request_part"] in shared] for phase, rows in phase_rows.items()}

    stability = [
        {"phase": "P0", "usable_batches": 107, "first_pass_valid": 107, "retry_recovered": 0, "controlled_repairs": 0, "failure_modes": "historical frozen baseline"},
        {"phase": "P1", "usable_batches": len(parts1), "first_pass_valid": 99, "retry_recovered": len(recovery_parts), "controlled_repairs": repaired1, "failure_modes": json.dumps(classify_failures(args.p1_validation), ensure_ascii=False)},
        {"phase": "P2", "usable_batches": len(parts2), "first_pass_valid": 102, "retry_recovered": 4, "controlled_repairs": repaired2, "failure_modes": "5 first-pass SMILES copy errors; 4 retry recovered; 1 audited copy-only repair"},
        {"phase": "P3", "usable_batches": len(parts3), "first_pass_valid": 104, "retry_recovered": 3, "controlled_repairs": repaired3, "failure_modes": json.dumps({"smiles_copy_error": 3}, ensure_ascii=False)},
    ]

    baseline_ids = ids(shared_rows["P0"])
    baseline_top20 = ids(top(shared_rows["P0"], 20))
    baseline_top50 = ids(top(shared_rows["P0"], 50))
    selection_summary = []
    for phase, rows in shared_rows.items():
        current_ids = ids(rows)
        t20, t50 = ids(top(rows, 20)), ids(top(rows, 50))
        selection_summary.append({
            "phase": phase,
            "shared_batches": len(shared),
            "selected": len(rows),
            "eligible": sum(row["eligible"] for row in rows),
            "overlap_with_p0": len(current_ids & baseline_ids),
            "new_vs_p0": len(current_ids - baseline_ids),
            "dropped_vs_p0": len(baseline_ids - current_ids),
            "top20_overlap_with_p0": len(t20 & baseline_top20),
            "top50_overlap_with_p0": len(t50 & baseline_top50),
        })

    pairwise = []
    phases = ("P0", "P1", "P2", "P3")
    for index, left_phase in enumerate(phases):
        for right_phase in phases[index + 1 :]:
            left_rows, right_rows = shared_rows[left_phase], shared_rows[right_phase]
            left_ids, right_ids = ids(left_rows), ids(right_rows)
            left20, right20 = ids(top(left_rows, 20)), ids(top(right_rows, 20))
            left50, right50 = ids(top(left_rows, 50)), ids(top(right_rows, 50))
            pairwise.append({
                "comparison": f"{left_phase}-{right_phase}",
                "selection_overlap": len(left_ids & right_ids),
                "selection_jaccard": round(len(left_ids & right_ids) / len(left_ids | right_ids), 6),
                "top20_overlap": len(left20 & right20),
                "top50_overlap": len(left50 & right50),
            })

    anchors = []
    lookups = {phase: {row["candidate_id"]: row for row in rows} for phase, rows in phase_rows.items()}
    for candidate_id, blind_id in ANCHORS.items():
        for phase in ("P0", "P1", "P2", "P3"):
            row = lookups[phase].get(candidate_id)
            anchors.append({
                "blind_id": blind_id,
                "candidate_id": candidate_id,
                "phase": phase,
                "selected": bool(row),
                "rank": row.get("rank", "") if row else "",
                "llm_score": row.get("llm_score_0to100", "") if row else "",
                "category": row.get("selection_category", "not_selected") if row else "not_selected",
                "priority": row.get("review_priority", "") if row else "",
                "score_basis": row.get("score_basis", "") if row else "",
                "known_risks": row.get("known_risks", "") if row else "",
            })

    p1_usage = token_usage(args.p1_run)
    p1_recovery_usage = token_usage(args.p1_recovery_run)
    p1_retry_usage = token_usage(args.p1_retry_audit)
    p3_usage = token_usage(args.p3_run)
    p3_retry_usage = token_usage(args.p3_retry_audit)
    tokens = {
        "P1_initial": p1_usage,
        "P1_recovery_current": p1_recovery_usage,
        "P1_recovery_failed_attempt_audit": p1_retry_usage,
        "P1_total": add_usage(p1_usage, p1_recovery_usage, p1_retry_usage),
        "P2": token_usage(args.p2_run),
        "P3_current": p3_usage,
        "P3_failed_attempt_audit": p3_retry_usage,
        "P3_total": add_usage(p3_usage, p3_retry_usage),
    }
    summary = {
        "protocol": {"model": "qwen3.7-max", "candidate_batches": 107, "candidate_cards": 10700, "temperature": 0.5, "thinking": "disabled"},
        "fair_comparison_batches": len(shared),
        "stability": stability,
        "selection_on_shared_batches": selection_summary,
        "pairwise_overlap": pairwise,
        "token_usage_retained_raw_responses": tokens,
        "token_usage_note": "P2 streaming raw responses did not retain usage fields; its zero-valued counters mean unavailable, not zero API consumption.",
        "main_finding": "P2 most directly reflects the three candidate-specific outcomes. P3 produces distinct bidirectional transfer on untested candidates: it can prioritize uncontrolled-reactivity risks and avoid mechanically transferring a failed analogue, but this risk application is not fully consistent across similar acidic structures.",
        "claim_boundary": "Prompt responsiveness and technical stability do not establish superior electrochemical performance; prospective blinded experiments are required.",
    }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_csv(args.output_dir / "protocol_stability.csv", stability, list(stability[0]))
    write_csv(args.output_dir / "selection_summary_shared107.csv", selection_summary, list(selection_summary[0]))
    write_csv(args.output_dir / "pairwise_overlap.csv", pairwise, list(pairwise[0]))
    write_csv(args.output_dir / "experimental_anchor_evolution.csv", anchors, list(anchors[0]))

    top_rows = []
    for phase, rows in shared_rows.items():
        for rank, row in enumerate(top(rows, 20), 1):
            top_rows.append({"phase": phase, "global_rank": rank, **row})
    top_fields = ["phase", "global_rank", "request_part", "candidate_id", "llm_score_0to100", "model_score", "review_priority", "score_basis", "known_risks"]
    write_csv(args.output_dir / "top20_shared107.csv", top_rows, top_fields)

    markdown = """# Qwen P0-P3: prompts with experimental feedback compared

## 1. What the test is for

Over the same 10,700 candidates, the same Qwen model and the same parameters, only the experimental knowledge in the prompt changes; the question is how the selections, scores, rationales and risk judgements move. "Improvement" here means the judgement lines up better with known experimental limits. It does not mean predictive performance has been shown to improve.

## 2. What each prompt adds over P0

All four share P0's electrolyte knowledge, DFT interpretation, scoring rules and candidate cards. The only difference is the experimental context added.

| Prompt | Added over P0 | Judgement it aims to improve |
|---|---|---|
| P0 | none | first-round structure/DFT baseline |
| P1 | B031 positive but concentration-dependent: high Li/Cu CE, lower Li/Li polarisation, full-cell retention at particular concentrations | recognising film-forming candidates that work but need concentration tuning |
| P2 | P1 + B016 negative + B034 mixed | not over-rating a candidate on favourable DFT or a local anode metric alone |
| P3 | P2 + five manual insights generalised from the three cases | carrying concentration, test endpoint and anode-to-full-cell translation risk over to untested molecules |

P3's insights are not new experimental facts. They are cross-case rules drawn from the three cases and reviewed by hand:

| Experimental basis | Insight added to P3 |
|---|---|
| B034: Li/Li polarisation improved, full cell did not | a local anode improvement is not a full-cell benefit |
| B016: structure/DFT look reasonable, but CE, voltage window and full-cell behaviour are poor | a strong film-forming tendency can also mean irreversible loss or runaway decomposition |
| the concentration and endpoint differences between B031 and B034 | the effect depends on concentration and on which endpoint is measured; Li/Cu, Li/Li and the full cell all have to be read together |
| the three cases are positive, negative and mixed | keep the successes alongside the failures and the trade-offs |
| only three molecules have been tested | structural similarity can flag a risk; it cannot extrapolate experimental performance |

## 3. How the overall screening result changes

| Prompt | Selected | Shared with P0 | Added / dropped vs P0 | P0 Top20 kept |
|---|---:|---:|---:|---:|
| P0 | 1,442 | 1,442 | 0 / 0 | 20/20 |
| P1 | 1,437 | 926 | 511 / 516 | 7/20 |
| P2 | 1,451 | 902 | 549 / 540 | 13/20 |
| P3 | 1,429 | 901 | 528 / 541 | 11/20 |

The added context clearly changes the candidate set without shifting all scores up or down. Among molecules selected by both, the median score change is 0 in every group; only 28/30/27 molecules rose by at least 10 points under P1/P2/P3, and 46/53/38 fell by at least 10. The change is concentrated in a few structures that got reinterpreted, not a global drift in scores.

## 4. Direct response on the three experimental molecules

The three tested molecules only check whether the model understood the feedback. They are excluded from the second round's ranking, so their score changes are not used to judge the quality of the next round's candidates.

| Molecule | P0 | P1 | P2 | P3 | Main change |
|---|---|---|---|---|---|
| B031 | 92, #1 | 92, #1 | 92, #1 | 92, #1 | score already saturated; the rationale moves from low LUMO / ring opening to citing the positive experiment, and the risks move to concentration, irreversible loss and impedance |
| B016 | 83, #5 | 85, #3 | 55, #13, control | 82, #4 | P2 reproduces the negative feedback most directly; P3 still keeps the full-cell and voltage-window risks. This score gap reflects how the context was organised around a reference case, and does not enter the second-round ranking |
| B034 | not selected | not selected | 68, #12, low | not selected | P2 identifies the mixed result - polarisation improved, no full-cell benefit - explicitly |

## 5. Representative changes on the other molecules

These molecules carry no experimental label. They show how a prompt carries a rule across, but nothing about them settles real performance.

| Molecule | Score change | How the LLM rationale changed | Scientific reading |
|---|---|---|---|
| VS_C02205 | 58 -> 84/84/82 | from "LUMO -2.21 eV, over-reduction negative control" to "strong sacrificial reduction, double-bond polymerisation and CF3 promoting LiF", while keeping the over-consumption risk | the P1 positive case turns high reactivity from a flat veto into a trade-off about dose and self-limiting film formation |
| VS_C19937 | 85 -> 55/45/not selected | from "favourable LUMO and a sulfur/fluorine composite SEI" to "free sulfonic acid consumes Li directly, corrodes, and upsets the salt balance" | every feedback version weighs basic chemical compatibility more heavily |
| VS_C04019 | P2 78 -> P3 58 | P2 stresses the LiF-precursor density of the perfluorinated heterocycle; P3 stresses LUMO -2.15 eV, rapid consumption, low CE and rising impedance | a direct instance of P3's insight that a strong film-forming tendency can also run away |
| VS_C17849 | P2 55 -> P3 77 | P2 treats it as a failure control because it resembles B016; P3 returns to this molecule's own sulfate ester, LUMO, molecular weight and narrow gap | shows that structural similarity does not transfer an experimental result; the higher score is not evidence it works |
| VS_C09277 / VS_C21966 | P2 -> P3: 78 -> 55 / 55 -> 78 | both carry a free carboxylic acid; for the first, P3 lets the acidity risk override a favourable LUMO, while for the second it re-emphasises the film-forming potential of a fluorinated carboxylate | the manual insight does change the judgement, but it is applied inconsistently to the same class of risk, so it needs several models and expert review |

## 6. What each prompt improves most clearly

- **P1: from a rigid threshold to a reactivity-dose trade-off.** For highly reactive candidates it discusses fast film formation, self-limiting behaviour and concentration tuning far more - but it has only positive cases, so it over-generalises easily.
- **P2: the most direct candidate-specific experimental calibration.** Across the reference cases it separates positive, negative and mixed results, and distinguishes a local anode improvement from a full-cell benefit. VS_C17849 also shows it can over-extend a failure case to an analogue.
- **P3: a cross-case transfer different from P2's.** It pays more attention to over-reaction, concentration and endpoint risk, and at the same time does less mechanical extrapolation from "similar structure" to "same performance". The movement goes both ways, and it is still inconsistent across similar acidic structures, so it has to be judged on untested candidates and later experiments rather than on score changes.

Overall, experimental feedback does move Qwen from ranking on structure and DFT alone to judging on structure/DFT plus concentration, endpoint and failure risk. P2 mainly preserves the direct constraints of the original experimental cases; P3 goes further and changes how risk is carried over to untested molecules. They are two different context strategies, and whether either actually improves discovery efficiency has to be settled by blinded review of untested candidates and by prospective experiments.
"""
    (args.output_dir / "README.md").write_text(markdown, encoding="utf-8")

    prompt_rows = [
        {"Prompt": "P0", "added_vs_p0": "none", "intended_improvement": "first-round structure/DFT baseline"},
        {"Prompt": "P1", "added_vs_p0": "B031 positive, concentration-dependent", "intended_improvement": "efficacy and dose limits"},
        {"Prompt": "P2", "added_vs_p0": "P1 + B016 negative + B034 mixed", "intended_improvement": "curbing DFT-only optimism"},
        {"Prompt": "P3", "added_vs_p0": "P2 + five manual cross-case insights", "intended_improvement": "carrying over concentration, endpoint and full-cell risk"},
    ]
    insight_rows = [
        {"experimental_basis": "B034", "manual_insight": "a local anode improvement is not a full-cell benefit"},
        {"experimental_basis": "B016", "manual_insight": "a strong film-forming tendency can also cause irreversible loss or runaway decomposition"},
        {"experimental_basis": "B031 + B034", "manual_insight": "the effect depends on concentration and on the endpoint measured"},
        {"experimental_basis": "the positive, negative and mixed cases", "manual_insight": "keep successes alongside failures and trade-offs"},
        {"experimental_basis": "only three molecules tested", "manual_insight": "structural similarity flags risk; it does not extrapolate performance"},
    ]
    selection_rows = [
        {"Prompt": row["phase"], "selected": row["selected"], "overlap_with_p0": row["overlap_with_p0"], "added": row["new_vs_p0"], "dropped": row["dropped_vs_p0"], "p0_top20_kept": row["top20_overlap_with_p0"]}
        for row in selection_summary
    ]
    expression_rows = [
        {"molecule": "B031", "score_change": "92 -> 92/92/92", "rationale_and_risk_change": "from low LUMO / ring opening to the positive experiment plus concentration and irreversible-loss risk", "reading": "better stated evidence; the score was already saturated"},
        {"molecule": "B016", "score_change": "83 -> 85/55/82", "rationale_and_risk_change": "P2 reproduces the negative feedback directly; P3 still keeps the full-cell and voltage-window risks", "reading": "a diagnostic of feedback comprehension only; not part of the second-round ranking"},
        {"molecule": "B034", "score_change": "not selected -> not selected/68/not selected", "rationale_and_risk_change": "P2 identifies improved polarisation with no full-cell benefit", "reading": "the mixed-endpoint trade-off is recognised"},
    ]
    transfer_rows = [
        {"molecule": "VS_C02205", "score_change": "P0 58 -> P1/P2/P3 84/84/82", "llm_explanation_change": "over-reduction negative control -> sacrificial reduction / double-bond polymerisation, keeping the dose and self-limiting risks", "reading": "the positive case brings in a reactivity-dose trade-off"},
        {"molecule": "VS_C19937", "score_change": "P0 85 -> P1/P2/P3 55/45/not selected", "llm_explanation_change": "favourable LUMO / S,F-containing SEI -> free sulfonic acid consuming Li directly, and corrosion", "reading": "the feedback versions weigh chemical compatibility more"},
        {"molecule": "VS_C04019", "score_change": "P2 78 -> P3 58", "llm_explanation_change": "LiF-precursor density -> over-reduction, rapid consumption and rising impedance", "reading": "P3 carries over the runaway film-formation risk"},
        {"molecule": "VS_C17849", "score_change": "P2 55 -> P3 77", "llm_explanation_change": "B016-analogue failure control -> reweighed on its own DFT and structure", "reading": "P3 does less mechanical analogy; that is not evidence it works"},
        {"molecule": "VS_C09277 / VS_C21966", "score_change": "P2 -> P3: 78 -> 55 / 55 -> 78", "llm_explanation_change": "both are free carboxylic acids; P3 lets risk dominate for one and film-forming potential for the other", "reading": "P3 changes the judgement but stays inconsistent on the same class of risk"},
    ]
    document = f"""<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Qwen P0-P3 prompt comparison</title><style>
body{{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;margin:0;background:#f3f7f7;color:#183237}}main{{max-width:1440px;margin:auto;padding:28px}}h1{{margin-bottom:4px}}.sub{{color:#587178}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:22px 0}}.card,section{{background:#fff;border:1px solid #d8e4e5;border-radius:12px;padding:18px}}section{{margin:16px 0}}.n{{font-size:27px;font-weight:750;color:#126b65}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{text-align:left;vertical-align:top;border-bottom:1px solid #e4ecec;padding:8px;min-width:90px}}th{{position:sticky;top:0;background:#e7f2f1}}td:nth-last-child(-n+2){{min-width:300px}}.note{{border-left:4px solid #c99416;background:#fff7dd;padding:12px}}@media(max-width:620px){{main{{padding:12px}}}}
</style></head><body><main><h1>Qwen P0-P3: prompts with experimental feedback compared</h1><p class='sub'>The same 10,700 candidates; the only variable is the experimental knowledge in the prompt</p>
<div class='cards'><div class='card'><div class='n'>1,442</div>P0 selections</div><div class='card'><div class='n'>7/20</div>P1 keeps of P0 Top20</div><div class='card'><div class='n'>13/20</div>P2 keeps of P0 Top20</div><div class='card'><div class='n'>11/20</div>P3 keeps of P0 Top20</div></div>
<section><h2>What each prompt adds</h2>{html_table(prompt_rows, ['Prompt', 'added_vs_p0', 'intended_improvement'])}</section>
<section><h2>How P3's insights were derived</h2>{html_table(insight_rows, ['experimental_basis', 'manual_insight'])}</section>
<section><h2>Changes in the candidate set</h2>{html_table(selection_rows, ['Prompt', 'selected', 'overlap_with_p0', 'added', 'dropped', 'p0_top20_kept'])}<p>The median score change among jointly selected molecules is 0 in every group; the visible change sits in a few reinterpreted structures rather than a global drift.</p></section>
<section><h2>Direct response on the three experimental molecules</h2><p>The three tested molecules only check whether the model understood the feedback; they are excluded from the second round's ranking.</p>{html_table(expression_rows, ['molecule', 'score_change', 'rationale_and_risk_change', 'reading'])}</section>
<section><h2>Representative changes on other molecules</h2>{html_table(transfer_rows, ['molecule', 'score_change', 'llm_explanation_change', 'reading'])}</section>
<section><h2>Conclusions</h2><p><strong>P1:</strong> foregrounds the reactivity-dose trade-off, but over-transfers easily from a single positive case.</p><p><strong>P2:</strong> absorbs candidate-specific positive, negative and mixed results most directly, and can over-transfer a failure to an analogue.</p><p><strong>P3:</strong> strengthens the runaway-reaction risk and reduces mechanical analogy at the same time, giving a two-way transfer unlike P2's; it is still not fully consistent on the same class of risk.</p><p class='note'>P2 and P3 are different context strategies. Which is better has to be settled by blinded review of untested candidates and prospective experiments.</p></section>
</main></body></html>"""
    (args.output_dir / "report.html").write_text(document, encoding="utf-8")

    tested_ids = set(ANCHORS)
    untested_rows = {
        phase: [row for row in rows if row["candidate_id"] not in tested_ids]
        for phase, rows in phase_rows.items()
    }
    top10 = {phase: top(rows, 10) for phase, rows in untested_rows.items()}
    top20 = {phase: top(rows, 20) for phase, rows in untested_rows.items()}
    if any(len(rows) != 10 for rows in top10.values()):
        raise ValueError("each phase must provide ten eligible untested candidates")
    if any(len(rows) != 20 for rows in top20.values()):
        raise ValueError("each phase must provide twenty eligible untested candidates")
    metadata = {row["candidate_id"]: row for row in read_csv(args.candidate_cards)}
    reported_ids = {row["candidate_id"] for rows in top20.values() for row in rows}
    missing_metadata = sorted(reported_ids - set(metadata))
    if missing_metadata:
        raise ValueError(f"candidate metadata missing for: {missing_metadata}")

    top20_rows = []
    for phase in phases:
        for rank, row in enumerate(top20[phase], 1):
            top20_rows.append({"phase": phase, "global_rank": rank, **row})
    write_csv(args.output_dir / "top20_untested_shared107.csv", top20_rows, top_fields)

    top10_sets = {phase: {row["candidate_id"] for row in rows} for phase, rows in top10.items()}
    top10_rank = {
        phase: {row["candidate_id"]: (rank, row) for rank, row in enumerate(rows, 1)}
        for phase, rows in top10.items()
    }
    union_ids = sorted(
        set().union(*top10_sets.values()),
        key=lambda candidate_id: (
            min(top10_rank[phase].get(candidate_id, (99,))[0] for phase in phases),
            candidate_id,
        ),
    )
    matrix_rows = []
    for candidate_id in union_ids:
        row = {"candidate": candidate_id, "formula": metadata[candidate_id]["formula"]}
        for phase in phases:
            value = top10_rank[phase].get(candidate_id)
            row[phase] = "—" if value is None else f"#{value[0]} · {value[1]['llm_score_0to100']:.0f}"
        matrix_rows.append(row)

    top20_sets = {phase: {row["candidate_id"] for row in rows} for phase, rows in top20.items()}
    top20_rank = {
        phase: {row["candidate_id"]: (rank, row) for rank, row in enumerate(rows, 1)}
        for phase, rows in top20.items()
    }
    top20_union_ids = sorted(
        set().union(*top20_sets.values()),
        key=lambda candidate_id: (
            min(top20_rank[phase].get(candidate_id, (99,))[0] for phase in phases),
            candidate_id,
        ),
    )
    top20_matrix_rows = []
    for candidate_id in top20_union_ids:
        row = {"candidate": candidate_id, "formula": metadata[candidate_id]["formula"]}
        for phase in phases:
            value = top20_rank[phase].get(candidate_id)
            row[phase] = "—" if value is None else f"#{value[0]} · {value[1]['llm_score_0to100']:.0f}"
        top20_matrix_rows.append(row)

    p0_top20 = top20_sets["P0"]
    top20_change_rows = []
    for phase in ("P1", "P2", "P3"):
        additions = [row["candidate_id"] for row in top20[phase] if row["candidate_id"] not in p0_top20]
        removals = [row["candidate_id"] for row in top20["P0"] if row["candidate_id"] not in top20_sets[phase]]
        never_selected = sum(candidate_id not in {row["candidate_id"] for row in phase_rows["P0"]} for candidate_id in additions)
        top20_change_rows.append(
            {
                "phase": phase,
                "overlap_with_p0": f"{len(top20_sets[phase] & p0_top20)}/20",
                "entered_top20": "; ".join(additions),
                "left_top20": "; ".join(removals),
                "new_and_not_selected_by_p0": never_selected,
            }
        )

    phase_lookup = {
        phase: {row["candidate_id"]: row for row in rows}
        for phase, rows in phase_rows.items()
    }
    phase_tables = []
    for phase in phases:
        rows = []
        for rank, selection in enumerate(top10[phase], 1):
            candidate_id = selection["candidate_id"]
            meta = metadata[candidate_id]
            baseline = phase_lookup["P0"].get(candidate_id)
            rows.append(
                {
                    "rank": rank,
                    "candidate": candidate_id,
                    "formula": meta["formula"],
                    "SMILES": meta["smiles_canonical"],
                    "llm_score": f"{selection['llm_score_0to100']:.0f}",
                    "DFT": f"LUMO {float(meta['dft_LUMO_eV']):.2f} eV · gap {float(meta['dft_gap_eV']):.2f} eV · F{meta['n_fluorine']}",
                    "vs_p0": "baseline" if phase == "P0" else ("not selected by P0" if baseline is None else f"P0 selected at {baseline['llm_score_0to100']:.0f}"),
                    "llm_rationale": selection["score_basis"],
                    "llm_main_risk": selection["known_risks"],
                }
            )
        phase_tables.append((phase, rows))

    evolution_comments = {
        "VS_C07373": "A core candidate throughout; the description moves from ideal LUMO and high stability to also weighing PFAS, solubility, rapid consumption and gassing.",
        "VS_C07875": "P0 stresses controlled LiF film formation; P2 adds the FEC analogy and dose; P3 further stresses initial irreversible capacity and the concentration window.",
        "VS_C02588": "P0 rates it high almost unconditionally; P1 and P2 begin stressing high reactivity, storage and bulk electrolyte stability.",
        "VS_C01862": "P0 reports no obvious structural risk; P3 states that too high a concentration may keep consuming, which is the clearest case of an experimental limit entering the risk language.",
        "VS_C01994": "P1 discusses local reactivity; P3 adds high-voltage cathode compatibility, widening the judgement from the anode SEI alone to both interfaces.",
    }

    def compact_description(row: dict | None) -> str:
        if row is None:
            return "—"
        basis = str(row["score_basis"])
        risk = str(row["known_risks"])
        return f"{row['llm_score_0to100']:.0f} | {basis} Risks: {risk}"

    top20_example_specs = [
        ("P1", "VS_C04355", "The positive context pushed a 72-point candidate into the Top20 while playing down the risk that a free OH consumes Li directly - an over-optimistic case an expert needs to correct."),
        ("P1", "VS_C00910", "From a linear ester forming too weak a film to competing with the solvent at high concentration; the formulation language is more realistic, but no mechanistic evidence was added."),
        ("P2", "VS_C00980", "The same LUMO goes from \"too high, hard to reduce sacrificially\" to \"ideal\", 58 to 88 points. That is a full reversal of the interpretation and cannot be read as a reliable improvement."),
        ("P2", "VS_C01338", "From a generic fluorinated-lactone judgement to the FEC analogy, adding ring-opening gassing, concentration and impedance risk; the trade-off reads closer to additive development."),
        ("P3", "VS_C03696", "The score is unchanged, but the risk moves from a static over-reduction threshold to whether the reaction self-limits and whether it keeps consuming - the main value of the manual insight."),
        ("P3", "VS_C01994", "From a molecular-weight efficiency risk to high-voltage cathode compatibility, widening the judgement from the anode SEI to fit across both interfaces."),
    ]
    top20_expression_rows = []
    for phase, candidate_id, interpretation in top20_example_specs:
        if candidate_id not in top20_sets[phase] - p0_top20:
            raise ValueError(f"Top20 expression example is not new in {phase}: {candidate_id}")
        top20_expression_rows.append(
            {
                "phase_and_candidate": f"{phase} · {candidate_id}",
                "p0_description": compact_description(phase_lookup["P0"].get(candidate_id)),
                "new_description": compact_description(phase_lookup[phase].get(candidate_id)),
                "expert_reading": interpretation,
            }
        )

    evolution_rows = []
    for candidate_id, comment in evolution_comments.items():
        evolution_rows.append(
            {
                "candidate": candidate_id,
                "P0": compact_description(phase_lookup["P0"].get(candidate_id)),
                "P1": compact_description(phase_lookup["P1"].get(candidate_id)),
                "P2": compact_description(phase_lookup["P2"].get(candidate_id)),
                "P3": compact_description(phase_lookup["P3"].get(candidate_id)),
                "expert_comment": comment,
            }
        )

    phase_sections = "".join(
        f"<section><h2>{phase} Top10</h2>{html_table(rows, ['rank', 'candidate', 'formula', 'SMILES', 'llm_score', 'DFT', 'vs_p0', 'llm_rationale', 'llm_main_risk'])}</section>"
        for phase, rows in phase_tables
    )
    expert_document = f"""<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Qwen P0-P3 Top10/Top20, read as an electrolyte expert</title><style>
body{{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;margin:0;background:#f2f6f7;color:#173137}}main{{max-width:1500px;margin:auto;padding:24px}}h1{{margin-bottom:4px}}h2{{margin-top:0}}.sub{{color:#5b7379}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:18px 0}}.card,section{{background:white;border:1px solid #d8e3e5;border-radius:12px;padding:16px}}section{{margin:14px 0}}.n{{font-size:25px;font-weight:750;color:#106a64}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:12px}}th,td{{text-align:left;vertical-align:top;border-bottom:1px solid #e5ecee;padding:7px;min-width:74px}}th{{background:#e7f2f1;position:sticky;top:0}}td:nth-last-child(-n+2){{min-width:270px}}code,.mono{{font-family:ui-monospace,Consolas,monospace}}.note{{border-left:4px solid #c59018;background:#fff7dd;padding:11px}}ul{{line-height:1.55}}@media(max-width:640px){{main{{padding:10px}}h1{{font-size:26px;line-height:1.2}}.sub{{overflow-wrap:anywhere}}}}
</style></head><body><main><h1>Qwen P0-P3 Top10/Top20, read as an electrolyte expert</h1><p class='sub'>The same 10,700 candidates; B031/B016/B034 excluded; high-scoring candidates compared on the existing weighted model score</p>
<div class='cards'><div class='card'><div class='n'>{len(union_ids)}</div>union of the four Top10s</div><div class='card'><div class='n'>{len(top10_sets['P0'] & top10_sets['P1'])}/10</div>P1 shared with P0</div><div class='card'><div class='n'>{len(top10_sets['P0'] & top10_sets['P2'])}/10</div>P2 shared with P0</div><div class='card'><div class='n'>{len(top10_sets['P0'] & top10_sets['P3'])}/10</div>P3 shared with P0</div><div class='card'><div class='n'>{len(top10_sets['P2'] & top10_sets['P3'])}/10</div>P3 shared with P2</div></div>
<section><h2>Read as an electrolyte expert</h2><ul><li><strong>P0:</strong> every Top10 entry is fluorinated, concentrated in cyclic esters, carbonates and sulfones, and all ten score 92. The judgement rests mainly on \"ideal LUMO + LiF film formation + large gap\", which separates them poorly - it really is descriptor-driven.</li><li><strong>P1:</strong> adding the B031 positive case alone leaves only 2 of the Top10 shared with P0. The rationales gain dose, concentration, self-limiting film formation, irreversible capacity and gassing, so the model has stopped asking only whether something can be reduced and started asking whether the reaction is controllable.</li><li><strong>P2:</strong> 7 shared with P0, so the core chemical scaffolds are fairly stable; the risk language turns more to rapid consumption, bulk stability and solubility. The positive, negative and mixed cases bring the judgement closer to real screening, but the Top10 is still mostly fluorinated cyclic molecules with favourable DFT.</li><li><strong>P3:</strong> only 3 shared with P2, so the manual insight really does reorder the untested candidates. Descriptions more often weigh initial irreversible loss, continued consumption, the concentration window, impedance and interfacial compatibility. Across the full candidate set, P3 also inherits a failed analogue's performance less mechanically - though it stays inconsistent on the same functional-group risk.</li></ul><p class='note'><strong>Overall:</strong> the improvement is real and chemically meaningful, but so far it is a calibration of rationale and risk - from a rigid orbital-energy judgement to reaction kinetics, dose, self-limitation, formulation and consequences across interfaces. It has not meaningfully widened the chemical types in the Top10, and it does not replace experimental validation.</p></section>
<section><h2>Top20, further conclusions</h2><ul><li><strong>P1:</strong> {len(top20_sets['P0'] & top20_sets['P1'])}/20 shared with P0. The positive case widens what counts as acceptable among highly reactive esters, lactones and heterocycles - but candidates like VS_C04355 show basic compatibility risks such as a free OH can get played down.</li><li><strong>P2:</strong> {len(top20_sets['P0'] & top20_sets['P2'])}/20 shared with P0, the closest of the three feedback versions to the baseline, while discussing gassing, rapid consumption, concentration and impedance more. VS_C00980's LUMO interpretation reverses outright, so prompt sensitivity remains.</li><li><strong>P3:</strong> {len(top20_sets['P0'] & top20_sets['P3'])}/20 shared with P0. Candidates P0 never selected start appearing in the Top20, with more weight on whether the reaction self-limits, on continued consumption, and on compatibility with both electrodes.</li></ul><p class='note'><strong>How far this can be read:</strong> \"added\" means newly entered that version's Top20, not that the molecule is newly selected. Many candidates tie at 88 points around the Top20 boundary, and some of the turnover comes from small differences in within-batch rank and confidence. The trustworthy change is the rationale and risk framing, not the exact order of 19th versus 21st.</p></section>
<section><h2>Top20 entries and exits against P0</h2>{html_table(top20_change_rows, ['phase', 'overlap_with_p0', 'entered_top20', 'left_top20', 'new_and_not_selected_by_p0'])}</section>
<section><h2>How the LLM describes newly entered Top20 candidates</h2>{html_table(top20_expression_rows, ['phase_and_candidate', 'p0_description', 'new_description', 'expert_reading'])}<p>Examples were chosen for the size of the change in interpretation and for scientific representativeness, keeping both the improvements and the inconsistencies so that a higher score is not read as an improvement by default.</p></section>
<section><h2>Top20 membership</h2>{html_table(top20_matrix_rows, ['candidate', 'formula', 'P0', 'P1', 'P2', 'P3'])}<p>Each cell is \"global rank &middot; LLM score\"; the union of the four Top20s holds {len(top20_union_ids)} untested candidates.</p></section>
<section><h2>Top10 membership</h2>{html_table(matrix_rows, ['candidate', 'formula', 'P0', 'P1', 'P2', 'P3'])}<p>Each cell is \"global rank &middot; LLM score\". The four groups hold 23 distinct candidates between them, so the prompt context clearly moves the high-score boundary.</p></section>
<section><h2>How the LLM's description of one molecule changes</h2>{html_table(evolution_rows, ['candidate', 'P0', 'P1', 'P2', 'P3', 'expert_comment'])}</section>
<section><h2>P2 to P3: the manual insight on untested molecules</h2>{html_table(transfer_rows[2:], ['molecule', 'score_change', 'llm_explanation_change', 'reading'])}<p>These come from the full 107-batch selection rather than the Top10, to show how P3 changes the way a rule carries over. They are not performance validation.</p></section>
{phase_sections}
<section><h2>How far this can be read</h2><p>Weighted score = 70% LLM score + 20% within-batch normalised rank + 10% confidence. Many candidates share 88 or 92 points, so a difference in rank must not be read as a precise difference in performance. Every untested candidate represents a priority and a mechanistic hypothesis, not a verified cycle life or Coulombic efficiency.</p></section>
</main></body></html>"""
    (args.output_dir / "top10_expert_comparison.html").write_text(expert_document, encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
