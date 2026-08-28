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

    markdown = """# Qwen P0–P3 实验反馈 Prompt 对比

## 1. 测试目的

在相同的 10,700 个候选、相同 Qwen 模型和参数下，只改变 Prompt 中的实验知识，观察分子选择、评分、理由和风险判断如何变化。这里的“优化”指判断是否更符合已知实验边界，不等同于已证明预测性能提高。

## 2. 每个 Prompt 比 P0 增加了什么

四组共用 P0 的电解液知识、DFT 解释、评分规则和候选卡；差异仅在新增实验上下文。

| Prompt | 相对 P0 的新增内容 | 最希望改善的判断 |
|---|---|---|
| P0 | 无 | 第一轮结构/DFT 基线 |
| P1 | B031 正向但浓度依赖：高 Li/Cu CE、较低 Li/Li 极化及特定浓度下的全电池保持 | 识别“有效但需要浓度优化”的成膜候选 |
| P2 | P1 + B016 负向 + B034 混合结果 | 避免仅凭有利 DFT/局部负极指标给出过高评价 |
| P3 | P2 + 由三例归纳的五条人工 insight | 将浓度、测试端点和负极—全电池转化风险迁移到未测试分子 |

P3 的 insight 不是新增实验事实，而是从三例中提取并人工审核的跨案例规则：

| 实验依据 | 加入 P3 的 insight |
|---|---|
| B034：Li/Li 极化改善但全电池未改善 | 局部负极改善不等于全电池获益 |
| B016：结构/DFT 看似合理但 CE、电压窗口和全电池表现较差 | 强成膜倾向也可能导致不可逆损失或失控分解 |
| B031 与 B034 的浓度、端点差异 | 效果依赖浓度和评价端点，需同时看 Li/Cu、Li/Li 与全电池 |
| 三例分别为正向、负向、混合 | 正例与失败/权衡案例应同时保留 |
| 只有三个已测分子 | 结构相似性只能提示风险，不能外推实验性能 |

## 3. 整体筛选结果如何变化

| Prompt | 选择数 | 与 P0 重合 | 相对 P0 新增 / 删除 | P0 Top20 保留 |
|---|---:|---:|---:|---:|
| P0 | 1,442 | 1,442 | 0 / 0 | 20/20 |
| P1 | 1,437 | 926 | 511 / 516 | 7/20 |
| P2 | 1,451 | 902 | 549 / 540 | 13/20 |
| P3 | 1,429 | 901 | 528 / 541 | 11/20 |

新增上下文明显改变了候选集合，但没有把全部分数整体抬高或压低。与 P0 共同入选的分子中，各组分数变化中位数均为 0；P1/P2/P3 分别只有 28/30/27 个分子升高至少 10 分，46/53/38 个降低至少 10 分。说明主要变化集中在少数被重新解释的结构，而不是全局分数漂移。

## 4. 三个实验分子的直接响应

三个已测分子仅用于检查模型是否理解反馈，第二轮会从候选排序中排除，因此其分数变化不用于直接评价下一轮候选质量。

| 分子 | P0 | P1 | P2 | P3 | 主要变化 |
|---|---|---|---|---|---|
| B031 | 92，#1 | 92，#1 | 92，#1 | 92，#1 | 分数已饱和；理由从低 LUMO/环开裂转为引用正向实验，风险转为浓度、不可逆损失和阻抗 |
| B016 | 83，#5 | 85，#3 | 55，#13，control | 82，#4 | P2 最直接复现负向反馈；P3 仍保留全电池和电压窗口风险。该分数差只反映上下文组织对参考案例的影响，不进入第二轮排序 |
| B034 | 未选 | 未选 | 68，#12，low | 未选 | P2 明确识别“极化改善但无全电池获益”的混合结果 |

## 5. 其他分子的代表性变化

这些分子没有实验标签，可用于观察 Prompt 如何迁移规则，但不能据此判断真实性能。

| 分子 | 分数变化 | LLM 理由如何改变 | 科学判读 |
|---|---|---|---|
| VS_C02205 | 58→84/84/82 | 从“LUMO −2.21 eV，过度还原负对照”改为“强牺牲还原、双键聚合和 CF3 促进 LiF”；同时保留过度消耗风险 | P1 正例使高反应性由刚性否决转为剂量与自限成膜权衡 |
| VS_C19937 | 85→55/45/未选 | 从“有利 LUMO 与含硫/氟复合 SEI”改为“游离磺酸会直接消耗 Li、腐蚀并扰乱盐平衡” | 各反馈版本均更重视基础化学相容性 |
| VS_C04019 | P2 78→P3 58 | P2 强调全氟杂环的 LiF 前驱体密度；P3 强调 LUMO −2.15 eV、快速消耗、低 CE 和阻抗增长 | 直接体现 P3 insight 中“强成膜倾向也可能失控”的迁移 |
| VS_C17849 | P2 55→P3 77 | P2 因类似 B016 而作为失败对照；P3 回到该分子自身的硫酸酯、LUMO、分子量和窄能隙权衡 | 体现“结构相似性不能直接转移实验结果”；升分不代表已证明有效 |
| VS_C09277 / VS_C21966 | P2→P3：78→55 / 55→78 | 两者都有游离羧酸；P3 对前者让酸性风险覆盖有利 LUMO，却对后者重新强调含氟羧酸盐成膜可能 | 人工 insight 确实改变了判断，但同类风险应用仍不一致，需多模型和专家复核 |

## 6. 每个 Prompt 最能体现的优化

- **P1：从刚性阈值转向反应性—剂量权衡。** 对高反应候选更多讨论能否快速成膜、自限和浓度优化；但只有正例，容易过度推广。
- **P2：候选特异实验校准最直接。** 在参考案例中能区分正向、负向和混合结果，并明确区分局部负极改善与全电池收益；VS_C17849 也显示它可能把失败案例过度外推给类似物。
- **P3：形成了不同于 P2 的跨案例迁移。** 它一方面加强对过度反应、浓度和端点风险的关注，另一方面减少“结构相似即性能相同”的机械外推。其变化是双向的，且对相似酸性结构仍有不一致，因此应以未测试候选和后续实验评价，而不能仅从分数变化判断优劣。

总体上，实验反馈确实让 Qwen 从单纯结构/DFT 排序转向“结构/DFT + 浓度 + 端点 + 失败风险”的判断。P2 主要保留原始实验案例的直接约束，P3 则进一步改变未测试分子的风险迁移方式。两者代表不同的上下文策略，是否真正提高发现效率，必须依据未测试候选的盲审和前瞻实验验证。
"""
    (args.output_dir / "README.md").write_text(markdown, encoding="utf-8")

    prompt_rows = [
        {"Prompt": "P0", "新增内容": "无", "最希望改善": "第一轮结构/DFT基线"},
        {"Prompt": "P1", "新增内容": "B031正向、浓度依赖结果", "最希望改善": "有效性与剂量边界"},
        {"Prompt": "P2", "新增内容": "P1 + B016负向 + B034混合", "最希望改善": "抑制DFT-only过度乐观"},
        {"Prompt": "P3", "新增内容": "P2 + 五条人工跨案例insight", "最希望改善": "浓度、端点和全电池风险迁移"},
    ]
    insight_rows = [
        {"实验依据": "B034", "人工insight": "局部负极改善不等于全电池获益"},
        {"实验依据": "B016", "人工insight": "强成膜倾向也可能导致不可逆损失或失控分解"},
        {"实验依据": "B031 + B034", "人工insight": "效果依赖浓度与评价端点"},
        {"实验依据": "正向/负向/混合三例", "人工insight": "成功与失败/权衡案例同时保留"},
        {"实验依据": "仅三个已测分子", "人工insight": "结构相似性只提示风险，不外推性能"},
    ]
    selection_rows = [
        {"Prompt": row["phase"], "选择数": row["selected"], "与P0重合": row["overlap_with_p0"], "新增": row["new_vs_p0"], "删除": row["dropped_vs_p0"], "P0 Top20保留": row["top20_overlap_with_p0"]}
        for row in selection_summary
    ]
    expression_rows = [
        {"分子": "B031", "评分变化": "92→92/92/92", "理由/风险变化": "从低LUMO/环开裂，转为正向实验与浓度、不可逆损失风险", "判读": "证据表达改善，分数已饱和"},
        {"分子": "B016", "评分变化": "83→85/55/82", "理由/风险变化": "P2直接复现负向反馈；P3仍保留全电池与电压窗口风险", "判读": "仅作反馈理解诊断，不进入第二轮排序"},
        {"分子": "B034", "评分变化": "未选→未选/68/未选", "理由/风险变化": "P2识别极化改善但无全电池收益", "判读": "混合端点权衡被识别"},
    ]
    transfer_rows = [
        {"分子": "VS_C02205", "分数变化": "P0 58→P1/P2/P3 84/84/82", "LLM解释变化": "过度还原负对照→牺牲还原/双键聚合；保留剂量与自限风险", "判读": "正例带来反应性—剂量权衡"},
        {"分子": "VS_C19937", "分数变化": "P0 85→P1/P2/P3 55/45/未选", "LLM解释变化": "有利LUMO/含硫氟SEI→游离磺酸直接耗Li与腐蚀", "判读": "反馈版本更重视化学相容性"},
        {"分子": "VS_C04019", "分数变化": "P2 78→P3 58", "LLM解释变化": "LiF前驱体密度→过度还原、快速消耗与阻抗增长", "判读": "P3迁移失控成膜风险"},
        {"分子": "VS_C17849", "分数变化": "P2 55→P3 77", "LLM解释变化": "B016类似物失败对照→按自身DFT/结构重新权衡", "判读": "P3减少机械类比，不代表已证明有效"},
        {"分子": "VS_C09277 / VS_C21966", "分数变化": "P2→P3：78→55 / 55→78", "LLM解释变化": "同为游离羧酸，P3分别采取风险压倒与成膜潜力优先", "判读": "P3改变判断但同类风险仍不一致"},
    ]
    document = f"""<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Qwen P0–P3 Prompt 对比</title><style>
body{{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;margin:0;background:#f3f7f7;color:#183237}}main{{max-width:1440px;margin:auto;padding:28px}}h1{{margin-bottom:4px}}.sub{{color:#587178}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:22px 0}}.card,section{{background:#fff;border:1px solid #d8e4e5;border-radius:12px;padding:18px}}section{{margin:16px 0}}.n{{font-size:27px;font-weight:750;color:#126b65}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{text-align:left;vertical-align:top;border-bottom:1px solid #e4ecec;padding:8px;min-width:90px}}th{{position:sticky;top:0;background:#e7f2f1}}td:nth-last-child(-n+2){{min-width:300px}}.note{{border-left:4px solid #c99416;background:#fff7dd;padding:12px}}@media(max-width:620px){{main{{padding:12px}}}}
</style></head><body><main><h1>Qwen P0–P3 实验反馈 Prompt 对比</h1><p class='sub'>10,700 个相同候选；只比较 Prompt 实验知识对筛选判断的影响</p>
<div class='cards'><div class='card'><div class='n'>1,442</div>P0选择数</div><div class='card'><div class='n'>7/20</div>P1保留P0 Top20</div><div class='card'><div class='n'>13/20</div>P2保留P0 Top20</div><div class='card'><div class='n'>11/20</div>P3保留P0 Top20</div></div>
<section><h2>Prompt 增加了什么</h2>{html_table(prompt_rows, ['Prompt', '新增内容', '最希望改善'])}</section>
<section><h2>P3 insight 如何得到</h2>{html_table(insight_rows, ['实验依据', '人工insight'])}</section>
<section><h2>候选集合变化</h2>{html_table(selection_rows, ['Prompt', '选择数', '与P0重合', '新增', '删除', 'P0 Top20保留'])}<p>共同入选分子的分数变化中位数均为0；明显变化集中于少数被重新解释的结构，而非全局分数漂移。</p></section>
<section><h2>三个实验分子的直接响应</h2><p>三个已测分子仅用于检查模型是否理解反馈，第二轮会从候选排序中排除。</p>{html_table(expression_rows, ['分子', '评分变化', '理由/风险变化', '判读'])}</section>
<section><h2>其他分子的代表性变化</h2>{html_table(transfer_rows, ['分子', '分数变化', 'LLM解释变化', '判读'])}</section>
<section><h2>结论</h2><p><strong>P1：</strong>突出反应性—剂量权衡，但容易从单个正例过度迁移。</p><p><strong>P2：</strong>最直接吸收正向、负向和混合的候选特异结果，也可能过度迁移失败类似物。</p><p><strong>P3：</strong>同时加强失控反应风险、减少机械类比，形成不同于 P2 的双向迁移；同类风险处理仍不完全一致。</p><p class='note'>P2与P3代表不同上下文策略，优劣需由未测试候选的盲审和前瞻实验验证。</p></section>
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
        row = {"候选": candidate_id, "分子式": metadata[candidate_id]["formula"]}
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
        row = {"候选": candidate_id, "分子式": metadata[candidate_id]["formula"]}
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
                "版本": phase,
                "与P0重合": f"{len(top20_sets[phase] & p0_top20)}/20",
                "新进入Top20": "；".join(additions),
                "退出Top20": "；".join(removals),
                "新增中P0未选择": never_selected,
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
                    "排名": rank,
                    "候选": candidate_id,
                    "分子式": meta["formula"],
                    "SMILES": meta["smiles_canonical"],
                    "LLM分数": f"{selection['llm_score_0to100']:.0f}",
                    "DFT": f"LUMO {float(meta['dft_LUMO_eV']):.2f} eV · gap {float(meta['dft_gap_eV']):.2f} eV · F{meta['n_fluorine']}",
                    "相对P0": "基线" if phase == "P0" else ("P0未选" if baseline is None else f"P0已选 {baseline['llm_score_0to100']:.0f}分"),
                    "LLM选择理由": selection["score_basis"],
                    "LLM主要风险": selection["known_risks"],
                }
            )
        phase_tables.append((phase, rows))

    evolution_comments = {
        "VS_C07373": "始终是核心候选；描述从理想LUMO/高稳定性，逐步加入PFAS、溶解度、快速消耗和产气权衡。",
        "VS_C07875": "P0强调可控LiF成膜；P2加入FEC类比与剂量；P3进一步强调初始不可逆容量和浓度窗口。",
        "VS_C02588": "P0接近无条件高评价；P1/P2开始强调高反应性、储存及本体电解液稳定性。",
        "VS_C01862": "P0称未发现明显结构风险；P3明确提出浓度过高可能持续消耗，最能体现实验边界进入风险语言。",
        "VS_C01994": "P1主要讨论局域反应性；P3增加高电压正极兼容性，判断从单一负极SEI扩展到界面协同。",
    }

    def compact_description(row: dict | None) -> str:
        if row is None:
            return "—"
        basis = str(row["score_basis"])
        risk = str(row["known_risks"])
        return f"{row['llm_score_0to100']:.0f}分｜{basis} 风险：{risk}"

    top20_example_specs = [
        ("P1", "VS_C04355", "正例上下文把72分候选推入Top20，但弱化了游离OH直接耗锂风险；这是需要专家纠偏的过度乐观例子。"),
        ("P1", "VS_C00910", "从线性酯成膜能力不足，转向浓度过高时与溶剂竞争；配方语言更实际，但机理证据没有增加。"),
        ("P2", "VS_C00980", "同一LUMO由‘过高、难牺牲还原’变成‘理想’，58→88分；这是显著的解释反转，不能视为可靠优化。"),
        ("P2", "VS_C01338", "从一般含氟内酯判断转为FEC类比，并加入开环产气、浓度和阻抗风险；权衡更接近添加剂开发。"),
        ("P3", "VS_C03696", "分数不变，但风险从静态过还原阈值转为反应能否自限、是否持续消耗，体现人工insight的主要价值。"),
        ("P3", "VS_C01994", "从分子量效率风险转向高电压正极兼容性，使判断由负极SEI扩展到跨界面适配。"),
    ]
    top20_expression_rows = []
    for phase, candidate_id, interpretation in top20_example_specs:
        if candidate_id not in top20_sets[phase] - p0_top20:
            raise ValueError(f"Top20 expression example is not new in {phase}: {candidate_id}")
        top20_expression_rows.append(
            {
                "版本/候选": f"{phase} · {candidate_id}",
                "P0表达": compact_description(phase_lookup["P0"].get(candidate_id)),
                "新版本表达": compact_description(phase_lookup[phase].get(candidate_id)),
                "电解液专家判读": interpretation,
            }
        )

    evolution_rows = []
    for candidate_id, comment in evolution_comments.items():
        evolution_rows.append(
            {
                "候选": candidate_id,
                "P0": compact_description(phase_lookup["P0"].get(candidate_id)),
                "P1": compact_description(phase_lookup["P1"].get(candidate_id)),
                "P2": compact_description(phase_lookup["P2"].get(candidate_id)),
                "P3": compact_description(phase_lookup["P3"].get(candidate_id)),
                "专家解读": comment,
            }
        )

    phase_sections = "".join(
        f"<section><h2>{phase} Top10</h2>{html_table(rows, ['排名', '候选', '分子式', 'SMILES', 'LLM分数', 'DFT', '相对P0', 'LLM选择理由', 'LLM主要风险'])}</section>"
        for phase, rows in phase_tables
    )
    expert_document = f"""<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Qwen P0–P3 Top10/Top20 电解液专家对比</title><style>
body{{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;margin:0;background:#f2f6f7;color:#173137}}main{{max-width:1500px;margin:auto;padding:24px}}h1{{margin-bottom:4px}}h2{{margin-top:0}}.sub{{color:#5b7379}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:18px 0}}.card,section{{background:white;border:1px solid #d8e3e5;border-radius:12px;padding:16px}}section{{margin:14px 0}}.n{{font-size:25px;font-weight:750;color:#106a64}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:12px}}th,td{{text-align:left;vertical-align:top;border-bottom:1px solid #e5ecee;padding:7px;min-width:74px}}th{{background:#e7f2f1;position:sticky;top:0}}td:nth-last-child(-n+2){{min-width:270px}}code,.mono{{font-family:ui-monospace,Consolas,monospace}}.note{{border-left:4px solid #c59018;background:#fff7dd;padding:11px}}ul{{line-height:1.55}}@media(max-width:640px){{main{{padding:10px}}h1{{font-size:26px;line-height:1.2}}.sub{{overflow-wrap:anywhere}}}}
</style></head><body><main><h1>Qwen P0–P3 Top10/Top20 电解液专家对比</h1><p class='sub'>相同10,700个候选；排除B031/B016/B034；按既有模型加权分数比较各版本高分候选</p>
<div class='cards'><div class='card'><div class='n'>{len(union_ids)}</div>四组Top10并集</div><div class='card'><div class='n'>{len(top10_sets['P0'] & top10_sets['P1'])}/10</div>P1与P0重合</div><div class='card'><div class='n'>{len(top10_sets['P0'] & top10_sets['P2'])}/10</div>P2与P0重合</div><div class='card'><div class='n'>{len(top10_sets['P0'] & top10_sets['P3'])}/10</div>P3与P0重合</div><div class='card'><div class='n'>{len(top10_sets['P2'] & top10_sets['P3'])}/10</div>P3与P2重合</div></div>
<section><h2>电解液专家结论</h2><ul><li><strong>P0：</strong>Top10全部为含氟候选，集中于环状酯/碳酸酯/砜；10个均为92分。判断主要依赖“理想LUMO + LiF成膜 + 大能隙”，区分度有限，确实偏描述符驱动。</li><li><strong>P1：</strong>只加入B031正例后，Top10与P0仅重合2个。理由明显增加剂量、浓度、自限成膜、不可逆容量和产气等表述，说明模型不再只问“能否还原”，而开始问“反应是否可控”。</li><li><strong>P2：</strong>与P0重合7个，核心化学骨架较稳定；风险语言更多涉及快速消耗、本体稳定性和溶解度。正/负/混合案例使判断更接近实际筛选，但Top10仍主要由有利DFT的含氟环状分子组成。</li><li><strong>P3：</strong>与P2仅重合3个，说明人工insight确实改变了未测试候选的排序。描述更常把初始不可逆损失、持续消耗、浓度窗口、阻抗和界面兼容性纳入权衡。全量候选中的例证也显示P3会减少机械继承失败类似物的性能，但同类官能团风险仍有不一致。</li></ul><p class='note'><strong>总体判断：</strong>这种优化是有效且有化学意义的，但目前主要体现为“理由和风险校准”——从死板的轨道能级判断转向反应动力学、剂量、自限性、配方和跨界面后果。它尚未显著拓宽Top10化学类型，也不能替代实验验证。</p></section>
<section><h2>Top20补充结论</h2><ul><li><strong>P1：</strong>与P0仅重合{len(top20_sets['P0'] & top20_sets['P1'])}/20，正向案例显著扩大了对高反应性酯、内酯和杂环的接受范围；但VS_C04355等候选显示游离OH等基础相容性风险可能被弱化。</li><li><strong>P2：</strong>与P0重合{len(top20_sets['P0'] & top20_sets['P2'])}/20，是三种反馈版本中最接近基线的一组，同时更多讨论产气、快速消耗、浓度和阻抗；VS_C00980的LUMO解释发生反转，说明仍有Prompt敏感性。</li><li><strong>P3：</strong>与P0重合{len(top20_sets['P0'] & top20_sets['P3'])}/20，Top20开始出现P0完全未选择的候选，并更强调反应是否自限、持续消耗和正负极兼容性。</li></ul><p class='note'><strong>边界解释：</strong>“新增”是新进入该版本Top20，不等于都是新选择分子。Top20边界有大量88分并列，部分成员更替来自批内名次和置信度的细小差异；最可信的变化是理由与风险框架，而不是第19与第21名的精确次序。</p></section>
<section><h2>Top20相对P0的新增与退出</h2>{html_table(top20_change_rows, ['版本', '与P0重合', '新进入Top20', '退出Top20', '新增中P0未选择'])}</section>
<section><h2>新增Top20候选的LLM表达变化</h2>{html_table(top20_expression_rows, ['版本/候选', 'P0表达', '新版本表达', '电解液专家判读'])}<p>例子按解释变化幅度和科学代表性选择，并同时保留改善与不一致，避免把所有升分都解释为优化。</p></section>
<section><h2>Top20成员对照</h2>{html_table(top20_matrix_rows, ['候选', '分子式', 'P0', 'P1', 'P2', 'P3'])}<p>单元格为“全局名次 · LLM分数”；四组Top20并集共{len(top20_union_ids)}个未测试候选。</p></section>
<section><h2>Top10成员变化</h2>{html_table(matrix_rows, ['候选', '分子式', 'P0', 'P1', 'P2', 'P3'])}<p>单元格为“全局名次 · LLM分数”。四组共23个不同候选，说明Prompt上下文对高分边界有明显影响。</p></section>
<section><h2>同一分子的LLM描述前后变化</h2>{html_table(evolution_rows, ['候选', 'P0', 'P1', 'P2', 'P3', '专家解读'])}</section>
<section><h2>P2→P3人工 insight 的未测试分子例证</h2>{html_table(transfer_rows[2:], ['分子', '分数变化', 'LLM解释变化', '判读'])}<p>这些例证来自完整107批选择，不限于Top10，用于说明P3如何改变规则迁移；它们不是性能验证。</p></section>
{phase_sections}
<section><h2>阅读边界</h2><p>加权分数 = 70% LLM分数 + 20%批内归一化名次 + 10%置信度。大量候选同为88或92分，名次差不应解释为精确性能差异。所有未测试候选仅代表优先级与机制假设，不代表已验证的循环寿命或库仑效率。</p></section>
</main></body></html>"""
    (args.output_dir / "top10_expert_comparison.html").write_text(expert_document, encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
