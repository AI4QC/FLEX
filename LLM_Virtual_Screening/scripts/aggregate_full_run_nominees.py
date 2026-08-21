"""Aggregate a completed full-run LLM screen into molecule-level nominations.

The script uses only validated final successes. It does not call model APIs,
does not apply procurement weighting, and does not create blinded review
packets. The output is an audit-ready molecule nomination table plus a
consensus-first top200 input table for the next review/procurement step.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUN_ID = "li_full_v6_full_allmodels_v006_r1"
DEFAULT_MODELS = ("claude", "gemini", "gpt", "minimax", "qwen")
DEFAULT_CANDIDATE_POOL = ROOT / "LLM_Virtual_Screening/data/candidate_pool/candidate_cards_v004.jsonl"
DEFAULT_PROMPT_RUN_ROOT = ROOT / "LLM_Virtual_Screening/reports/prompt_runs"
DEFAULT_VALIDATION_ROOT = ROOT / "LLM_Virtual_Screening/reports/validation"
DEFAULT_OUTPUT_DIR = ROOT / "LLM_Virtual_Screening/reports/shortlists/li_full_v6_nomination_r1"


def portable_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(resolved)


def artifact_record(path: Path) -> dict[str, str] | None:
    if not filesystem_path(path).is_file():
        return None
    return {"path": portable_path(path), "sha256": file_sha256(path)}
TARGET_ID = "long_life_li_metal_battery_additive"

CARD_AUDIT_FIELDS = [
    "candidate_id",
    "analysis_id",
    "name",
    "smiles_canonical",
    "formula",
    "roles",
    "electrolyte_family",
    "mw",
    "n_heavy_atoms",
    "formal_charge",
    "n_fluorine",
    "n_oxygen",
    "n_nitrogen",
    "n_sulfur",
    "cluster_label",
    "cluster_confidence",
    "local_density_score",
    "dft_dataset_status",
    "dft_source",
    "dft_stage",
    "dft_generated_pool_index",
    "dft_pool_id",
    "dft_ml_id",
    "dft_HOMO_eV",
    "dft_LUMO_eV",
    "dft_gap_eV",
    "dft_dipole_moment_debye",
    "dft_esp_max_kcal_mol",
    "dft_esp_min_kcal_mol",
    "dft_esp_variance_kcal2_mol2",
    "dft_volume_ang3",
]

RECORD_FIELDS = [
    "run_id",
    "model_tag",
    "model_vendor",
    "model_id",
    "candidate_batch_id",
    "request_part",
    "selection_file",
    "selected_count",
    "candidate_id",
    "smiles",
    "rank",
    "normalized_rank_score",
    "llm_score_0to100",
    "confidence",
    "selection_category",
    "review_priority",
    "intended_role",
    "evidence_tier",
    "dft_action",
    "risk_flags",
    "risk_flag_count",
    "non_none_risk_flag_count",
    "missing_evidence",
    "main_mechanism",
    "score_basis",
    "why_it_may_help",
    "known_risks",
]

SUMMARY_BASE_FIELDS = [
    "prelim_rank",
    "candidate_id",
    "smiles",
    "consensus_tier",
    "model_count_eligible",
    "model_count_all",
    "eligible_nomination_count",
    "total_nomination_count",
    "control_nomination_count",
    "mean_llm_score_0to100",
    "median_llm_score_0to100",
    "max_llm_score_0to100",
    "mean_confidence",
    "max_confidence",
    "mean_normalized_rank_score",
    "normalized_rank_score_sum",
    "best_local_rank",
    "mean_local_rank",
    "high_priority_count",
    "medium_priority_count",
    "low_priority_count",
    "models_eligible",
    "models_all",
    "selection_categories",
    "review_priorities",
    "intended_roles",
    "risk_flags",
    "non_none_risk_flags",
    "risk_flag_mentions",
    "non_none_risk_flag_mentions",
    "risk_flag_free_nomination_count",
    "representative_main_mechanism",
    "representative_score_basis",
    "representative_known_risks",
]

MODEL_SUMMARY_FIELDS = [
    "model_tag",
    "selection_files",
    "nomination_records",
    "eligible_nomination_records",
    "unique_candidates_all",
    "unique_candidates_eligible",
    "mean_selected_per_batch",
    "mean_llm_score_0to100",
    "high_priority_records",
    "control_records",
]


def filesystem_path(path: Path) -> Path:
    resolved = path.resolve()
    if os.name != "nt":
        return resolved
    text = str(resolved)
    if text.startswith("\\\\?\\"):
        return Path(text)
    if text.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + text.lstrip("\\"))
    return Path("\\\\?\\" + text)


def resolve_project_path(path_value: str | Path) -> Path:
    path = Path(path_value)
    if path.is_absolute():
        return path
    return ROOT / path


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(filesystem_path(path).read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    with filesystem_path(path).open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                yield json.loads(line)


def write_json(path: Path, data: dict[str, Any]) -> None:
    filesystem_path(path.parent).mkdir(parents=True, exist_ok=True)
    filesystem_path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    fieldnames = unique_fieldnames(fieldnames)
    filesystem_path(path.parent).mkdir(parents=True, exist_ok=True)
    with filesystem_path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: csv_value(row.get(field, "")) for field in fieldnames})


def unique_fieldnames(fieldnames: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for field in fieldnames:
        if field in seen:
            continue
        seen.add(field)
        unique.append(field)
    return unique


def csv_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (list, tuple, set)):
        return ";".join(str(item) for item in value)
    return str(value)


def as_float(value: Any, default: float | None = None) -> float | None:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def as_int(value: Any, default: int | None = None) -> int | None:
    try:
        if value is None or value == "":
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def fmt_float(value: float | None, digits: int = 4) -> str:
    if value is None:
        return ""
    return f"{value:.{digits}f}"


def load_candidate_cards(path: Path) -> dict[str, dict[str, Any]]:
    cards: dict[str, dict[str, Any]] = {}
    for card in read_jsonl(path):
        candidate_id = str(card.get("candidate_id", ""))
        if candidate_id:
            cards[candidate_id] = card
    if not cards:
        raise ValueError(f"no candidate cards found in {path}")
    return cards


def model_from_stem(stem: str, models: Iterable[str]) -> str:
    for model in models:
        if f"_{model}_" in stem or stem.endswith(f"_{model}"):
            return model
    return "unknown"


def success_manifests(prompt_run_dir: Path, models: list[str]) -> list[Path]:
    paths: list[Path] = []
    for model in models:
        paths.extend(sorted((prompt_run_dir / model).glob("*.success.json")))
    return sorted(paths)


def validation_path_for(selection_path: Path, validation_dir: Path, model_tag: str) -> Path:
    return validation_dir / model_tag / f"{selection_path.stem}.validation.json"


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with filesystem_path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def success_manifest_is_usable(
    manifest: dict[str, Any],
    request_path: Path,
    selection_path: Path,
    raw_path: Path,
    validation_path: Path,
) -> bool:
    if manifest.get("ok") is not True:
        return False
    if str(manifest.get("validation_status", "")).lower() != "passed":
        return False
    artifacts = {
        "request": request_path,
        "selection": selection_path,
        "raw_response": raw_path,
        "validation": validation_path,
    }
    if any(not filesystem_path(path).is_file() for path in artifacts.values()):
        return False
    validation = read_json(validation_path)
    if validation.get("valid") is not True or int(validation.get("error_count", 0) or 0) != 0:
        return False
    hashes = manifest.get("sha256") if isinstance(manifest.get("sha256"), dict) else {}
    return all(not hashes.get(name) or file_sha256(path) == hashes[name] for name, path in artifacts.items())


def eligible_nomination(record: dict[str, Any]) -> bool:
    return (
        record.get("selection_category") == "dft_supported_shortlist"
        and record.get("intended_role") in {"additive", "possible_additive"}
    )


def risk_flags(candidate: dict[str, Any]) -> list[str]:
    flags = candidate.get("risk_flags", [])
    if not isinstance(flags, list):
        return []
    return [str(flag) for flag in flags if str(flag)]


def string_list(value: Any) -> str:
    if isinstance(value, list):
        return ";".join(str(item) for item in value)
    if value is None:
        return ""
    return str(value)


def part_from_selection_name(name: str) -> str:
    return name.split("_", 1)[0] if "_" in name else ""


def collect_nomination_records(
    run_id: str,
    prompt_run_dir: Path,
    validation_dir: Path,
    models: list[str],
    cards: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    model_batch_rows: list[dict[str, Any]] = []
    for success_path in success_manifests(prompt_run_dir, models):
        manifest = read_json(success_path)
        model_tag = str(manifest.get("model_tag") or model_from_stem(success_path.stem, models))
        selection_path = resolve_project_path(manifest["selection_path"])
        request_path = resolve_project_path(manifest["request_path"])
        raw_path = resolve_project_path(manifest["raw_response_path"])
        validation_path = (
            resolve_project_path(manifest["validation_path"])
            if manifest.get("validation_path")
            else validation_path_for(selection_path, validation_dir, model_tag)
        )
        if not success_manifest_is_usable(manifest, request_path, selection_path, raw_path, validation_path):
            skipped.append(
                {
                    "success_manifest": str(success_path),
                    "selection_path": str(selection_path),
                    "validation_path": str(validation_path),
                    "reason": "missing_or_invalid_success_validation",
                }
            )
            continue
        request = read_json(request_path)
        metadata = request.get("metadata", {})
        selection = read_json(selection_path)
        candidates = selection.get("candidates", [])
        selected_count = len(candidates)
        model_batch_rows.append(
            {
                "model_tag": model_tag,
                "selection_file": selection_path.name,
                "candidate_batch_id": metadata.get("candidate_batch_id", ""),
                "selected_count": selected_count,
            }
        )
        for candidate in candidates:
            candidate_id = str(candidate.get("candidate_id", ""))
            if candidate_id not in cards:
                skipped.append(
                    {
                        "success_manifest": str(success_path),
                        "selection_path": str(selection_path),
                        "candidate_id": candidate_id,
                        "reason": "candidate_missing_from_pool",
                    }
                )
                continue
            rank = as_int(candidate.get("rank"), 999) or 999
            normalized_rank = (selected_count - rank + 1) / selected_count if selected_count > 0 else 0.0
            flags = risk_flags(candidate)
            non_none_flags = [flag for flag in flags if flag != "none"]
            records.append(
                {
                    "run_id": run_id,
                    "model_tag": model_tag,
                    "model_vendor": metadata.get("model_vendor", ""),
                    "model_id": metadata.get("model_id", ""),
                    "candidate_batch_id": metadata.get("candidate_batch_id", ""),
                    "request_part": part_from_selection_name(selection_path.name),
                    "selection_file": selection_path.name,
                    "selected_count": selected_count,
                    "candidate_id": candidate_id,
                    "smiles": candidate.get("smiles", cards[candidate_id].get("smiles_canonical", "")),
                    "rank": rank,
                    "normalized_rank_score": normalized_rank,
                    "llm_score_0to100": as_float(candidate.get("llm_score_0to100")),
                    "confidence": as_float(candidate.get("confidence")),
                    "selection_category": candidate.get("selection_category", ""),
                    "review_priority": candidate.get("review_priority", ""),
                    "intended_role": candidate.get("intended_role", ""),
                    "evidence_tier": candidate.get("evidence_tier", ""),
                    "dft_action": candidate.get("dft_action", ""),
                    "risk_flags": flags,
                    "risk_flag_count": len(flags),
                    "non_none_risk_flag_count": len(non_none_flags),
                    "missing_evidence": string_list(candidate.get("missing_evidence", [])),
                    "main_mechanism": candidate.get("main_mechanism", ""),
                    "score_basis": candidate.get("score_basis", ""),
                    "why_it_may_help": candidate.get("why_it_may_help", ""),
                    "known_risks": candidate.get("known_risks", ""),
                }
            )
    return records, skipped, model_batch_rows


def numeric_values(records: list[dict[str, Any]], key: str) -> list[float]:
    values: list[float] = []
    for record in records:
        value = as_float(record.get(key))
        if value is not None:
            values.append(value)
    return values


def most_common_text(records: list[dict[str, Any]], key: str) -> str:
    values = [str(record.get(key, "")).strip() for record in records if str(record.get(key, "")).strip()]
    if not values:
        return ""
    return Counter(values).most_common(1)[0][0]


def consensus_tier(model_count: int) -> str:
    if model_count >= 5:
        return "5_model_consensus"
    if model_count == 4:
        return "4_model_consensus"
    if model_count == 3:
        return "3_model_consensus"
    if model_count == 2:
        return "2_model_consensus"
    return "single_model"


def aggregate_by_candidate(
    records: list[dict[str, Any]],
    cards: dict[str, dict[str, Any]],
    models: list[str],
) -> list[dict[str, Any]]:
    grouped: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        grouped[str(record["candidate_id"])].append(record)

    rows: list[dict[str, Any]] = []
    for candidate_id, all_records in grouped.items():
        eligible_records = [record for record in all_records if eligible_nomination(record)]
        card = cards[candidate_id]
        score_records = eligible_records if eligible_records else all_records
        scores = numeric_values(score_records, "llm_score_0to100")
        confidences = numeric_values(score_records, "confidence")
        norm_ranks = numeric_values(score_records, "normalized_rank_score")
        local_ranks = [int(record["rank"]) for record in score_records if as_int(record.get("rank")) is not None]
        models_all = sorted({record["model_tag"] for record in all_records})
        models_eligible = sorted({record["model_tag"] for record in eligible_records})
        risk_counter: Counter[str] = Counter()
        non_none_counter: Counter[str] = Counter()
        for record in all_records:
            for flag in record.get("risk_flags", []):
                risk_counter[str(flag)] += 1
                if flag != "none":
                    non_none_counter[str(flag)] += 1
        row: dict[str, Any] = {
            "candidate_id": candidate_id,
            "smiles": card.get("smiles_canonical", all_records[0].get("smiles", "")),
            "consensus_tier": consensus_tier(len(models_eligible)),
            "model_count_eligible": len(models_eligible),
            "model_count_all": len(models_all),
            "eligible_nomination_count": len(eligible_records),
            "total_nomination_count": len(all_records),
            "control_nomination_count": len(all_records) - len(eligible_records),
            "mean_llm_score_0to100": fmt_float(mean(scores), 4) if scores else "",
            "median_llm_score_0to100": fmt_float(median(scores), 4) if scores else "",
            "max_llm_score_0to100": fmt_float(max(scores), 4) if scores else "",
            "mean_confidence": fmt_float(mean(confidences), 4) if confidences else "",
            "max_confidence": fmt_float(max(confidences), 4) if confidences else "",
            "mean_normalized_rank_score": fmt_float(mean(norm_ranks), 6) if norm_ranks else "",
            "normalized_rank_score_sum": fmt_float(sum(norm_ranks), 6) if norm_ranks else "",
            "best_local_rank": min(local_ranks) if local_ranks else "",
            "mean_local_rank": fmt_float(mean(local_ranks), 4) if local_ranks else "",
            "high_priority_count": sum(1 for record in all_records if record.get("review_priority") == "high"),
            "medium_priority_count": sum(1 for record in all_records if record.get("review_priority") == "medium"),
            "low_priority_count": sum(1 for record in all_records if record.get("review_priority") == "low"),
            "models_eligible": models_eligible,
            "models_all": models_all,
            "selection_categories": sorted({str(record.get("selection_category", "")) for record in all_records}),
            "review_priorities": sorted({str(record.get("review_priority", "")) for record in all_records}),
            "intended_roles": sorted({str(record.get("intended_role", "")) for record in all_records}),
            "risk_flags": [f"{flag}:{count}" for flag, count in risk_counter.most_common()],
            "non_none_risk_flags": [f"{flag}:{count}" for flag, count in non_none_counter.most_common()],
            "risk_flag_mentions": sum(risk_counter.values()),
            "non_none_risk_flag_mentions": sum(non_none_counter.values()),
            "risk_flag_free_nomination_count": risk_counter.get("none", 0),
            "representative_main_mechanism": most_common_text(eligible_records or all_records, "main_mechanism"),
            "representative_score_basis": most_common_text(eligible_records or all_records, "score_basis"),
            "representative_known_risks": most_common_text(eligible_records or all_records, "known_risks"),
        }
        for field in CARD_AUDIT_FIELDS:
            row[field] = card.get(field, "")
        for model in models:
            model_records = [record for record in all_records if record["model_tag"] == model]
            model_eligible = [record for record in model_records if eligible_nomination(record)]
            model_scores = numeric_values(model_eligible or model_records, "llm_score_0to100")
            model_ranks = [int(record["rank"]) for record in model_eligible or model_records if as_int(record.get("rank")) is not None]
            row[f"{model}_nomination_count"] = len(model_records)
            row[f"{model}_eligible_count"] = len(model_eligible)
            row[f"{model}_max_score"] = fmt_float(max(model_scores), 4) if model_scores else ""
            row[f"{model}_best_rank"] = min(model_ranks) if model_ranks else ""
        rows.append(row)

    return sorted(rows, key=summary_sort_key)


def summary_sort_key(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        -int(row.get("model_count_eligible") or 0),
        -int(row.get("eligible_nomination_count") or 0),
        -as_float(row.get("mean_llm_score_0to100"), 0.0),
        -as_float(row.get("max_llm_score_0to100"), 0.0),
        -as_float(row.get("mean_normalized_rank_score"), 0.0),
        int(row.get("best_local_rank") or 999),
        int(row.get("non_none_risk_flag_mentions") or 0),
        str(row.get("candidate_id", "")),
    )


def add_prelim_ranks(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    family_counts: Counter[str] = Counter()
    cluster_counts: Counter[str] = Counter()
    group_counts: Counter[str] = Counter()
    ranked: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        family = str(row.get("electrolyte_family", "") or "unknown")
        cluster = str(row.get("cluster_label", "") or "unknown")
        group = f"{family}|cluster_{cluster}"
        family_counts[family] += 1
        cluster_counts[cluster] += 1
        group_counts[group] += 1
        new_row = dict(row)
        new_row["prelim_rank"] = index
        new_row["family_prelim_rank"] = family_counts[family]
        new_row["cluster_prelim_rank"] = cluster_counts[cluster]
        new_row["diversity_group_key"] = group
        new_row["diversity_group_prelim_rank"] = group_counts[group]
        ranked.append(new_row)
    return ranked


def model_summary(records: list[dict[str, Any]], model_batch_rows: list[dict[str, Any]], models: list[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for model in models:
        model_records = [record for record in records if record["model_tag"] == model]
        eligible_records = [record for record in model_records if eligible_nomination(record)]
        selected_counts = [int(row["selected_count"]) for row in model_batch_rows if row["model_tag"] == model]
        scores = numeric_values(model_records, "llm_score_0to100")
        rows.append(
            {
                "model_tag": model,
                "selection_files": len(selected_counts),
                "nomination_records": len(model_records),
                "eligible_nomination_records": len(eligible_records),
                "unique_candidates_all": len({record["candidate_id"] for record in model_records}),
                "unique_candidates_eligible": len({record["candidate_id"] for record in eligible_records}),
                "mean_selected_per_batch": fmt_float(mean(selected_counts), 4) if selected_counts else "",
                "mean_llm_score_0to100": fmt_float(mean(scores), 4) if scores else "",
                "high_priority_records": sum(1 for record in model_records if record.get("review_priority") == "high"),
                "control_records": sum(1 for record in model_records if not eligible_nomination(record)),
            }
        )
    return rows


def write_report(path: Path, manifest: dict[str, Any], model_rows: list[dict[str, Any]], top_rows: list[dict[str, Any]]) -> None:
    lines = [
        f"# Molecule Nomination Aggregation: {manifest['run_id']}",
        "",
        "## Scope",
        "",
        "- Aggregates validated final selections only; no API calls, no plotting, no procurement weighting.",
        "- Ranking is consensus-first and transparent, not a final experimental decision.",
        "- Private audit columns such as roles, DFT provenance, and compute IDs remain in the audit CSV and must be hidden before blinded expert review.",
        "",
        "## Counts",
        "",
        f"- Validated selection files: {manifest['validated_selection_files']}.",
        f"- Nomination records: {manifest['nomination_records']}.",
        f"- Unique nominated molecules: {manifest['unique_nominated_molecules']}.",
        f"- Top table rows: {manifest['top_rows']}.",
        "",
        "## Model Summary",
        "",
        "| model | records | eligible | unique_all | unique_eligible | mean_selected_per_batch |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in model_rows:
        lines.append(
            f"| {row['model_tag']} | {row['nomination_records']} | {row['eligible_nomination_records']} | "
            f"{row['unique_candidates_all']} | {row['unique_candidates_eligible']} | {row['mean_selected_per_batch']} |"
        )
    lines.extend(
        [
            "",
            "## Top 10 Preview",
            "",
            "| rank | candidate_id | models | eligible_count | mean_score | family | cluster | non_none_risk_mentions |",
            "| ---: | --- | ---: | ---: | ---: | --- | --- | ---: |",
        ]
    )
    for row in top_rows[:10]:
        lines.append(
            f"| {row['prelim_rank']} | {row['candidate_id']} | {row['model_count_eligible']} | "
            f"{row['eligible_nomination_count']} | {row['mean_llm_score_0to100']} | "
            f"{row.get('electrolyte_family', '')} | {row.get('cluster_label', '')} | {row['non_none_risk_flag_mentions']} |"
        )
    lines.extend(
        [
            "",
            "## Next Step",
            "",
            "Use the top200 input table for procurement/availability annotation, diversity checks, and then a separate blinded expert-review packet.",
            "",
        ]
    )
    filesystem_path(path.parent).mkdir(parents=True, exist_ok=True)
    filesystem_path(path).write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=DEFAULT_RUN_ID)
    parser.add_argument("--candidate-pool-jsonl", type=Path, default=DEFAULT_CANDIDATE_POOL)
    parser.add_argument("--prompt-run-dir", type=Path, default=None)
    parser.add_argument("--validation-dir", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--models", nargs="*", default=list(DEFAULT_MODELS))
    parser.add_argument("--top-n", type=int, default=200)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    models = list(args.models)
    prompt_run_dir = args.prompt_run_dir or DEFAULT_PROMPT_RUN_ROOT / args.run_id
    validation_dir = args.validation_dir or DEFAULT_VALIDATION_ROOT / args.run_id
    cards = load_candidate_cards(args.candidate_pool_jsonl)
    records, skipped, model_batch_rows = collect_nomination_records(
        args.run_id,
        prompt_run_dir,
        validation_dir,
        models,
        cards,
    )
    if skipped:
        raise ValueError(f"skipped {len(skipped)} records or files during aggregation; inspect skipped_records.csv")
    if not records:
        raise ValueError("no nomination records collected")
    summary_rows = add_prelim_ranks(aggregate_by_candidate(records, cards, models))
    top_rows = summary_rows[: args.top_n]
    model_rows = model_summary(records, model_batch_rows, models)

    summary_fields = (
        SUMMARY_BASE_FIELDS
        + ["family_prelim_rank", "cluster_prelim_rank", "diversity_group_key", "diversity_group_prelim_rank"]
        + CARD_AUDIT_FIELDS
        + [f"{model}_{suffix}" for model in models for suffix in ("nomination_count", "eligible_count", "max_score", "best_rank")]
    )
    manifest = {
        "run_id": args.run_id,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "candidate_pool_jsonl": portable_path(args.candidate_pool_jsonl),
        "prompt_run_dir": portable_path(prompt_run_dir),
        "validation_dir": portable_path(validation_dir),
        "sources": {
            "candidate_pool_jsonl": artifact_record(args.candidate_pool_jsonl),
        },
        "models": models,
        "validated_selection_files": len(model_batch_rows),
        "nomination_records": len(records),
        "unique_nominated_molecules": len(summary_rows),
        "top_rows": len(top_rows),
        "top_n": args.top_n,
        "ranking_rule": (
            "Consensus-first lexicographic ordering: model_count_eligible, eligible_nomination_count, "
            "mean_llm_score_0to100, max_llm_score_0to100, mean_normalized_rank_score, best_local_rank, "
            "non_none_risk_flag_mentions, candidate_id. This is not a final procurement or expert-review score."
        ),
        "outputs": {
            "all_selection_records": portable_path(args.output_dir / "all_selection_records.csv"),
            "molecule_nomination_summary": portable_path(args.output_dir / "molecule_nomination_summary.csv"),
            "top200_nomination_input": portable_path(args.output_dir / "top200_nomination_input.csv"),
            "model_nomination_summary": portable_path(args.output_dir / "model_nomination_summary.csv"),
            "report": portable_path(args.output_dir / "nomination_report.md"),
            "skipped_records": portable_path(args.output_dir / "skipped_records.csv"),
        },
    }
    write_csv(args.output_dir / "all_selection_records.csv", records, RECORD_FIELDS)
    write_csv(args.output_dir / "molecule_nomination_summary.csv", summary_rows, summary_fields)
    write_csv(args.output_dir / "top200_nomination_input.csv", top_rows, summary_fields)
    write_csv(args.output_dir / "model_nomination_summary.csv", model_rows, MODEL_SUMMARY_FIELDS)
    write_csv(args.output_dir / "skipped_records.csv", skipped, ["success_manifest", "selection_path", "validation_path", "candidate_id", "reason"])
    write_report(args.output_dir / "nomination_report.md", manifest, model_rows, top_rows)
    manifest["output_sha256"] = {
        name: file_sha256(ROOT / path)
        for name, path in manifest["outputs"].items()
        if filesystem_path(ROOT / path).is_file()
    }
    write_json(args.output_dir / "nomination_manifest.json", manifest)
    print(f"Wrote {len(records)} nomination records and {len(summary_rows)} unique molecules to {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
