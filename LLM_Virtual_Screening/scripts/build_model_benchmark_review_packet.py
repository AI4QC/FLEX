"""Build per-model benchmark shortlists and draft blind-review packets.

This script consumes the validated full-run nomination tables. It does not call
LLM APIs and does not infer commercial availability. When no procurement
annotation is supplied, candidates are ranked by model-only evidence and marked
as availability-pending draft rows.
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import html as html_lib
import json
import math
import os
import random
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any, Iterable

import requests


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODELS = ("claude", "gemini", "gpt", "minimax", "qwen")
DEFAULT_RUN_ID = "li_full_v6_full_allmodels_v006_r1"
DEFAULT_NOMINATION_DIR = ROOT / "LLM_Virtual_Screening/reports/shortlists/li_full_v6_nomination_r1"
DEFAULT_SELECTION_RECORDS = DEFAULT_NOMINATION_DIR / "all_selection_records.csv"
DEFAULT_MOLECULE_SUMMARY = DEFAULT_NOMINATION_DIR / "molecule_nomination_summary.csv"
DEFAULT_OUTPUT_DIR = ROOT / "LLM_Virtual_Screening/reports/shortlists/li_v6_avail_pool_r1"
DEFAULT_POOL_CSV = ROOT / "LLM_Virtual_Screening/reports/shortlists/li_v6_avail_pool_r1/per_model_topn.csv"
DEFAULT_SOLVENT_BENCHMARK_CSV = ROOT / (
    "LLM_Virtual_Screening/reports/review/li_v6_weighted_review_r1/solvent_benchmarks.csv"
)


def portable_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(resolved)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with filesystem_path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def artifact_record(path: Path | None) -> dict[str, str] | None:
    if path is None or not filesystem_path(path).is_file():
        return None
    return {"path": portable_path(path), "sha256": file_sha256(path)}

PER_MODEL_FIELDS = [
    "model_tag",
    "model_rank",
    "candidate_id",
    "smiles",
    "formula",
    "electrolyte_family",
    "model_rank_score_0to100",
    "combined_score_0to100",
    "availability_weight_applied",
    "availability_status",
    "availability_score_0to5",
    "draft_status",
    "llm_score_0to100",
    "normalized_rank_score",
    "confidence",
    "rank",
    "selection_category",
    "review_priority",
    "intended_role",
    "risk_flags",
    "candidate_batch_id",
    "request_part",
    "dft_dataset_status",
    "dft_HOMO_eV",
    "dft_LUMO_eV",
    "dft_gap_eV",
    "dft_dipole_moment_debye",
    "dft_esp_max_kcal_mol",
    "dft_esp_min_kcal_mol",
    "dft_volume_ang3",
]

AVAILABILITY_FIELDS = [
    "candidate_id",
    "smiles",
    "formula",
    "electrolyte_family",
    "selected_by_models",
    "model_count_in_topn",
    "best_model_rank",
    "best_model_rank_score_0to100",
    "availability_status",
    "availability_score_0to5",
    "supplier_name",
    "catalog_id",
    "purchasable_url",
    "purity",
    "package_size",
    "price_estimate",
    "lead_time",
    "shipping_constraints",
    "notes",
]

BLIND_FIELDS = [
    "blind_id",
    "smiles",
    "formula",
    "structural_family",
    "mw",
    "n_heavy_atoms",
    "formal_charge",
    "n_fluorine",
    "n_oxygen",
    "n_nitrogen",
    "n_sulfur",
    "dft_dataset_status",
    "dft_HOMO_eV",
    "dft_LUMO_eV",
    "dft_gap_eV",
    "dft_dipole_moment_debye",
    "dft_esp_max_kcal_mol",
    "dft_esp_min_kcal_mol",
    "dft_esp_variance_kcal2_mol2",
    "dft_volume_ang3",
    "score_structure_1to5",
    "score_additive_plausibility_1to5",
    "score_interface_1to5",
    "score_safety_feasibility_1to5",
    "score_synthesis_feasibility_1to5",
    "overall_1to5",
    "decision_keep_uncertain_reject",
    "reviewer_comments",
]

PRIVATE_FIELDS = [
    "blind_id",
    "candidate_id",
    "smiles",
    "selected_by_models",
    "model_count_in_topn",
    "best_model_rank",
    "best_model_rank_score_0to100",
    "best_combined_score_0to100",
    "availability_status",
    "availability_score_0to5",
    "analysis_id",
    "name",
    "roles",
    "cluster_label",
    "cluster_confidence",
    "local_density_score",
    "dft_source",
    "dft_stage",
    "dft_generated_pool_index",
    "dft_pool_id",
    "dft_ml_id",
]

MEMBERSHIP_FIELDS = [
    "blind_id",
    "candidate_id",
    "model_tag",
    "model_rank",
    "model_rank_score_0to100",
    "combined_score_0to100",
    "llm_score_0to100",
    "confidence",
    "rank",
    "selection_category",
    "review_priority",
    "intended_role",
    "risk_flags",
    "candidate_batch_id",
    "request_part",
]

FORBIDDEN_BLIND_FIELDS = {
    "candidate_id",
    "model_tag",
    "model_rank",
    "model_rank_score_0to100",
    "combined_score_0to100",
    "llm_score_0to100",
    "confidence",
    "rank",
    "roles",
    "origin",
    "dft_source",
    "dft_stage",
    "dft_generated_pool_index",
    "dft_pool_id",
    "dft_ml_id",
    "analysis_id",
    "name",
}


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


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with filesystem_path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_optional_csv_rows(path: Path | None) -> list[dict[str, str]]:
    if path is None or not path.exists():
        return []
    return read_csv_rows(path)


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    filesystem_path(path.parent).mkdir(parents=True, exist_ok=True)
    with filesystem_path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: csv_value(row.get(field, "")) for field in fieldnames})


def write_json(path: Path, data: dict[str, Any]) -> None:
    filesystem_path(path.parent).mkdir(parents=True, exist_ok=True)
    filesystem_path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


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
        return int(float(value))
    except (TypeError, ValueError):
        return default


def fmt_float(value: float | None, digits: int = 4) -> str:
    if value is None:
        return ""
    return f"{value:.{digits}f}"


def eligible_nomination(record: dict[str, Any]) -> bool:
    return (
        record.get("selection_category") == "dft_supported_shortlist"
        and record.get("intended_role") in {"additive", "possible_additive"}
    )


def model_rank_score(record: dict[str, Any]) -> float:
    llm_score = as_float(record.get("llm_score_0to100"), 0.0) or 0.0
    norm_rank = as_float(record.get("normalized_rank_score"), 0.0) or 0.0
    confidence = as_float(record.get("confidence"), 0.0) or 0.0
    return (0.70 * llm_score) + (0.20 * norm_rank * 100.0) + (0.10 * confidence * 100.0)


def load_summary_by_candidate(path: Path) -> dict[str, dict[str, str]]:
    rows = read_csv_rows(path)
    summary = {row["candidate_id"]: row for row in rows if row.get("candidate_id")}
    if not summary:
        raise ValueError(f"no molecule summary rows found in {path}")
    return summary


def load_availability_by_candidate(path: Path | None) -> dict[str, dict[str, str]]:
    if path is None:
        return {}
    if not filesystem_path(path).exists():
        raise FileNotFoundError(path)
    rows = read_csv_rows(path)
    return {row["candidate_id"]: row for row in rows if row.get("candidate_id")}


def load_allowed_model_candidates(path: Path | None) -> set[tuple[str, str]] | None:
    if path is None:
        return None
    if not filesystem_path(path).exists():
        raise FileNotFoundError(path)
    rows = read_csv_rows(path)
    allowed = {
        (str(row.get("model_tag", "")), str(row.get("candidate_id", "")))
        for row in rows
        if row.get("model_tag") and row.get("candidate_id")
    }
    if not allowed:
        raise ValueError(f"no model/candidate rows found in {path}")
    return allowed


def best_record_key(record: dict[str, Any]) -> tuple[float, float, float, int, str]:
    return (
        model_rank_score(record),
        as_float(record.get("llm_score_0to100"), 0.0) or 0.0,
        as_float(record.get("normalized_rank_score"), 0.0) or 0.0,
        -(as_int(record.get("rank"), 999) or 999),
        str(record.get("candidate_id", "")),
    )


def candidate_sort_key(row: dict[str, Any]) -> tuple[float, float, float, int, str]:
    return (
        as_float(row.get("combined_score_0to100"), 0.0) or 0.0,
        as_float(row.get("model_rank_score_0to100"), 0.0) or 0.0,
        as_float(row.get("llm_score_0to100"), 0.0) or 0.0,
        -(as_int(row.get("rank"), 999) or 999),
        str(row.get("candidate_id", "")),
    )


def rank_model_candidates(
    records: list[dict[str, Any]],
    summary_by_candidate: dict[str, dict[str, str]],
    models: Iterable[str],
    top_per_model: int,
    availability_by_candidate: dict[str, dict[str, str]],
    availability_weight: float = 0.30,
    allowed_model_candidates: set[tuple[str, str]] | None = None,
) -> list[dict[str, Any]]:
    best_by_model_candidate: dict[tuple[str, str], dict[str, Any]] = {}
    for record in records:
        if not eligible_nomination(record):
            continue
        model = str(record.get("model_tag", ""))
        candidate_id = str(record.get("candidate_id", ""))
        if not model or not candidate_id or candidate_id not in summary_by_candidate:
            continue
        if allowed_model_candidates is not None and (model, candidate_id) not in allowed_model_candidates:
            continue
        key = (model, candidate_id)
        current = best_by_model_candidate.get(key)
        if current is None or best_record_key(record) > best_record_key(current):
            best_by_model_candidate[key] = record

    ranked_rows: list[dict[str, Any]] = []
    for model in models:
        model_rows: list[dict[str, Any]] = []
        for (record_model, candidate_id), record in best_by_model_candidate.items():
            if record_model != model:
                continue
            summary = summary_by_candidate[candidate_id]
            availability = availability_by_candidate.get(candidate_id, {})
            availability_score = as_float(availability.get("availability_score_0to5"))
            score = model_rank_score(record)
            if availability_score is None:
                combined_score = score
                availability_status = availability.get("availability_status") or "pending"
                availability_score_text = ""
                availability_weight_applied = "no"
                draft_status = "availability_pending_model_only"
            else:
                bounded_availability = min(max(availability_score, 0.0), 5.0)
                combined_score = ((1.0 - availability_weight) * score) + (availability_weight * bounded_availability * 20.0)
                availability_status = availability.get("availability_status") or "annotated"
                availability_score_text = fmt_float(bounded_availability, 2)
                availability_weight_applied = "yes"
                draft_status = "availability_weighted"
            model_rows.append(
                {
                    "model_tag": model,
                    "candidate_id": candidate_id,
                    "smiles": summary.get("smiles") or summary.get("smiles_canonical") or record.get("smiles", ""),
                    "formula": summary.get("formula", ""),
                    "electrolyte_family": summary.get("electrolyte_family", ""),
                    "model_rank_score_0to100": fmt_float(score, 4),
                    "combined_score_0to100": fmt_float(combined_score, 4),
                    "availability_weight_applied": availability_weight_applied,
                    "availability_status": availability_status,
                    "availability_score_0to5": availability_score_text,
                    "draft_status": draft_status,
                    "llm_score_0to100": record.get("llm_score_0to100", ""),
                    "normalized_rank_score": record.get("normalized_rank_score", ""),
                    "confidence": record.get("confidence", ""),
                    "rank": record.get("rank", ""),
                    "selection_category": record.get("selection_category", ""),
                    "review_priority": record.get("review_priority", ""),
                    "intended_role": record.get("intended_role", ""),
                    "risk_flags": record.get("risk_flags", ""),
                    "candidate_batch_id": record.get("candidate_batch_id", ""),
                    "request_part": record.get("request_part", ""),
                    "dft_dataset_status": summary.get("dft_dataset_status", ""),
                    "dft_HOMO_eV": summary.get("dft_HOMO_eV", ""),
                    "dft_LUMO_eV": summary.get("dft_LUMO_eV", ""),
                    "dft_gap_eV": summary.get("dft_gap_eV", ""),
                    "dft_dipole_moment_debye": summary.get("dft_dipole_moment_debye", ""),
                    "dft_esp_max_kcal_mol": summary.get("dft_esp_max_kcal_mol", ""),
                    "dft_esp_min_kcal_mol": summary.get("dft_esp_min_kcal_mol", ""),
                    "dft_volume_ang3": summary.get("dft_volume_ang3", ""),
                }
            )
        model_rows.sort(key=candidate_sort_key, reverse=True)
        for rank, row in enumerate(model_rows[:top_per_model], start=1):
            row["model_rank"] = rank
            ranked_rows.append(row)
    return ranked_rows


def group_by_candidate(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["candidate_id"])].append(row)
    return dict(grouped)


def build_availability_template(
    per_model_rows: list[dict[str, Any]],
    summary_by_candidate: dict[str, dict[str, str]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for candidate_id, candidate_rows in group_by_candidate(per_model_rows).items():
        summary = summary_by_candidate[candidate_id]
        best_rank_score = max(as_float(row.get("model_rank_score_0to100"), 0.0) or 0.0 for row in candidate_rows)
        best_model_rank = min(as_int(row.get("model_rank"), 999) or 999 for row in candidate_rows)
        rows.append(
            {
                "candidate_id": candidate_id,
                "smiles": summary.get("smiles") or summary.get("smiles_canonical", ""),
                "formula": summary.get("formula", ""),
                "electrolyte_family": summary.get("electrolyte_family", ""),
                "selected_by_models": ";".join(sorted({str(row["model_tag"]) for row in candidate_rows})),
                "model_count_in_topn": len({str(row["model_tag"]) for row in candidate_rows}),
                "best_model_rank": best_model_rank,
                "best_model_rank_score_0to100": fmt_float(best_rank_score, 4),
                "availability_status": "pending",
                "availability_score_0to5": "",
                "supplier_name": "",
                "catalog_id": "",
                "purchasable_url": "",
                "purity": "",
                "package_size": "",
                "price_estimate": "",
                "lead_time": "",
                "shipping_constraints": "",
                "notes": "",
            }
        )
    return sorted(rows, key=lambda row: (int(row["best_model_rank"]), -int(row["model_count_in_topn"]), row["candidate_id"]))


def build_blind_review_rows(
    per_model_rows: list[dict[str, Any]],
    summary_by_candidate: dict[str, dict[str, str]],
    seed: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    grouped = group_by_candidate(per_model_rows)
    candidate_ids = list(grouped)
    random.Random(seed).shuffle(candidate_ids)

    blind_rows: list[dict[str, Any]] = []
    private_rows: list[dict[str, Any]] = []
    membership_rows: list[dict[str, Any]] = []
    for index, candidate_id in enumerate(candidate_ids, start=1):
        blind_id = f"B{index:03d}"
        summary = summary_by_candidate[candidate_id]
        candidate_rows = sorted(grouped[candidate_id], key=lambda row: (str(row["model_tag"]), as_int(row.get("model_rank"), 999) or 999))
        model_tags = sorted({str(row["model_tag"]) for row in candidate_rows})
        best_model_rank = min(as_int(row.get("model_rank"), 999) or 999 for row in candidate_rows)
        best_model_score = max(as_float(row.get("model_rank_score_0to100"), 0.0) or 0.0 for row in candidate_rows)
        best_combined_score = max(as_float(row.get("combined_score_0to100"), 0.0) or 0.0 for row in candidate_rows)
        availability_scores = [row.get("availability_score_0to5", "") for row in candidate_rows if row.get("availability_score_0to5")]
        availability_statuses = sorted({str(row.get("availability_status", "pending")) for row in candidate_rows})

        blind_rows.append(
            {
                "blind_id": blind_id,
                "smiles": summary.get("smiles") or summary.get("smiles_canonical", ""),
                "formula": summary.get("formula", ""),
                "structural_family": summary.get("electrolyte_family", ""),
                "mw": summary.get("mw", ""),
                "n_heavy_atoms": summary.get("n_heavy_atoms", ""),
                "formal_charge": summary.get("formal_charge", ""),
                "n_fluorine": summary.get("n_fluorine", ""),
                "n_oxygen": summary.get("n_oxygen", ""),
                "n_nitrogen": summary.get("n_nitrogen", ""),
                "n_sulfur": summary.get("n_sulfur", ""),
                "dft_dataset_status": summary.get("dft_dataset_status", ""),
                "dft_HOMO_eV": summary.get("dft_HOMO_eV", ""),
                "dft_LUMO_eV": summary.get("dft_LUMO_eV", ""),
                "dft_gap_eV": summary.get("dft_gap_eV", ""),
                "dft_dipole_moment_debye": summary.get("dft_dipole_moment_debye", ""),
                "dft_esp_max_kcal_mol": summary.get("dft_esp_max_kcal_mol", ""),
                "dft_esp_min_kcal_mol": summary.get("dft_esp_min_kcal_mol", ""),
                "dft_esp_variance_kcal2_mol2": summary.get("dft_esp_variance_kcal2_mol2", ""),
                "dft_volume_ang3": summary.get("dft_volume_ang3", ""),
                "score_structure_1to5": "",
                "score_additive_plausibility_1to5": "",
                "score_interface_1to5": "",
                "score_safety_feasibility_1to5": "",
                "score_synthesis_feasibility_1to5": "",
                "overall_1to5": "",
                "decision_keep_uncertain_reject": "",
                "reviewer_comments": "",
            }
        )
        private_rows.append(
            {
                "blind_id": blind_id,
                "candidate_id": candidate_id,
                "smiles": summary.get("smiles") or summary.get("smiles_canonical", ""),
                "selected_by_models": ";".join(model_tags),
                "model_count_in_topn": len(model_tags),
                "best_model_rank": best_model_rank,
                "best_model_rank_score_0to100": fmt_float(best_model_score, 4),
                "best_combined_score_0to100": fmt_float(best_combined_score, 4),
                "availability_status": ";".join(availability_statuses) if availability_statuses else "pending",
                "availability_score_0to5": ";".join(availability_scores),
                "analysis_id": summary.get("analysis_id", ""),
                "name": summary.get("name", ""),
                "roles": summary.get("roles", ""),
                "cluster_label": summary.get("cluster_label", ""),
                "cluster_confidence": summary.get("cluster_confidence", ""),
                "local_density_score": summary.get("local_density_score", ""),
                "dft_source": summary.get("dft_source", ""),
                "dft_stage": summary.get("dft_stage", ""),
                "dft_generated_pool_index": summary.get("dft_generated_pool_index", ""),
                "dft_pool_id": summary.get("dft_pool_id", ""),
                "dft_ml_id": summary.get("dft_ml_id", ""),
            }
        )
        for row in candidate_rows:
            membership_rows.append(
                {
                    "blind_id": blind_id,
                    "candidate_id": candidate_id,
                    "model_tag": row.get("model_tag", ""),
                    "model_rank": row.get("model_rank", ""),
                    "model_rank_score_0to100": row.get("model_rank_score_0to100", ""),
                    "combined_score_0to100": row.get("combined_score_0to100", ""),
                    "llm_score_0to100": row.get("llm_score_0to100", ""),
                    "confidence": row.get("confidence", ""),
                    "rank": row.get("rank", ""),
                    "selection_category": row.get("selection_category", ""),
                    "review_priority": row.get("review_priority", ""),
                    "intended_role": row.get("intended_role", ""),
                    "risk_flags": row.get("risk_flags", ""),
                    "candidate_batch_id": row.get("candidate_batch_id", ""),
                    "request_part": row.get("request_part", ""),
                }
            )
    validate_blind_fields(blind_rows)
    validate_blind_mapping(blind_rows, private_rows, membership_rows)
    return blind_rows, private_rows, membership_rows


def validate_blind_fields(rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError("blind packet would be empty")
    fields = set(rows[0])
    forbidden = fields & FORBIDDEN_BLIND_FIELDS
    forbidden.update(field for field in fields if field.startswith("model") or field.startswith("llm") or "confidence" in field)
    if forbidden:
        raise ValueError(f"blind packet contains forbidden fields: {sorted(forbidden)}")


def validate_blind_mapping(
    blind_rows: list[dict[str, Any]],
    private_rows: list[dict[str, Any]],
    membership_rows: list[dict[str, Any]],
) -> None:
    """Fail before export if any public/private/model identity join is ambiguous."""
    blind_by_id = {str(row.get("blind_id", "")): row for row in blind_rows}
    private_by_id = {str(row.get("blind_id", "")): row for row in private_rows}
    if len(blind_by_id) != len(blind_rows) or "" in blind_by_id:
        raise ValueError("blind packet contains empty or duplicate blind_id values")
    if len(private_by_id) != len(private_rows) or "" in private_by_id:
        raise ValueError("private map contains empty or duplicate blind_id values")
    if set(blind_by_id) != set(private_by_id):
        raise ValueError("blind packet and private map have different blind_id sets")

    candidate_ids = [str(row.get("candidate_id", "")) for row in private_rows]
    if "" in candidate_ids or len(set(candidate_ids)) != len(candidate_ids):
        raise ValueError("private map contains empty or duplicate candidate_id values")
    for blind_id, private in private_by_id.items():
        if str(blind_by_id[blind_id].get("smiles", "")) != str(private.get("smiles", "")):
            raise ValueError(f"SMILES mismatch between blind and private rows for {blind_id}")

    seen_memberships: set[tuple[str, str, str]] = set()
    memberships_by_blind: dict[str, set[str]] = defaultdict(set)
    for row in membership_rows:
        blind_id = str(row.get("blind_id", ""))
        candidate_id = str(row.get("candidate_id", ""))
        model_tag = str(row.get("model_tag", ""))
        if blind_id not in private_by_id:
            raise ValueError(f"membership row references unknown blind_id: {blind_id}")
        if candidate_id != str(private_by_id[blind_id].get("candidate_id", "")):
            raise ValueError(f"membership candidate_id mismatch for {blind_id}")
        key = (blind_id, candidate_id, model_tag)
        if not model_tag or key in seen_memberships:
            raise ValueError(f"empty or duplicate model membership: {key}")
        seen_memberships.add(key)
        memberships_by_blind[blind_id].add(model_tag)

    for blind_id, private in private_by_id.items():
        expected_models = {item for item in str(private.get("selected_by_models", "")).split(";") if item}
        actual_models = memberships_by_blind.get(blind_id, set())
        if not actual_models or actual_models != expected_models:
            raise ValueError(f"model membership mismatch for {blind_id}")
        if int(private.get("model_count_in_topn", 0) or 0) != len(actual_models):
            raise ValueError(f"model_count_in_topn mismatch for {blind_id}")


def write_blind_markdown(path: Path, rows: list[dict[str, Any]], packet_id: str) -> None:
    lines = [
        f"# Blind Review Packet: {packet_id}",
        "",
        "Score each molecule before opening the private map.",
        "",
        "Scores use 1-5, where 5 is best. Leave a short comment for keep or reject decisions.",
        "",
    ]
    for row in rows:
        lines.extend(
            [
                f"## {row['blind_id']}",
                "",
                f"- SMILES: `{row['smiles']}`",
                f"- Formula: {row['formula']}",
                f"- Structural family: {row['structural_family']}",
                f"- F/O/N/S: {row['n_fluorine']}/{row['n_oxygen']}/{row['n_nitrogen']}/{row['n_sulfur']}",
                (
                    "- DFT: "
                    f"HOMO {row['dft_HOMO_eV']}, LUMO {row['dft_LUMO_eV']}, "
                    f"gap {row['dft_gap_eV']}, ESP min/max {row['dft_esp_min_kcal_mol']}/{row['dft_esp_max_kcal_mol']}"
                ),
                "",
                "Scores: structure __ / additive plausibility __ / interface __ / safety __ / synthesis __ / overall __",
                "Decision: keep / uncertain / reject",
                "Comments:",
                "",
            ]
        )
    filesystem_path(path.parent).mkdir(parents=True, exist_ok=True)
    filesystem_path(path).write_text("\n".join(lines), encoding="utf-8")


def pubchem_png_data_uri(cid: str, timeout_sec: int = 20) -> str:
    if not cid:
        return ""
    url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{cid}/PNG"
    response = requests.get(
        url,
        params={"image_size": "large"},
        timeout=timeout_sec,
        headers={"User-Agent": "ElectrolyteBlindReviewVisualPacket/0.1"},
    )
    response.raise_for_status()
    content_type = response.headers.get("Content-Type", "image/png").split(";")[0]
    if not content_type.startswith("image/"):
        raise ValueError(f"PubChem image response for CID {cid} was {content_type}")
    encoded = base64.b64encode(response.content).decode("ascii")
    return f"data:{content_type};base64,{encoded}"


def load_visual_image_cache(path: Path | None) -> dict[str, str]:
    if path is None or not path.exists():
        return {}
    text = filesystem_path(path).read_text(encoding="utf-8")
    pattern = re.compile(
        r'<section class="card" data-blind-id="([^"]+)">.*?<img class="structure"[^>]*src="([^"]+)"',
        re.S,
    )
    cache: dict[str, str] = {}
    for blind_id, src in pattern.findall(text):
        src = html_lib.unescape(src)
        if src.startswith("data:image/"):
            cache[blind_id] = src
    return cache


def solvent_benchmark_html(rows: list[dict[str, str]], text: dict[str, Any], esc: Any) -> str:
    if not rows:
        return ""

    row_html = []
    for row in rows:
        esp_min = row.get("esp_min_kcal_mol", "")
        esp_max = row.get("esp_max_kcal_mol", "")
        esp_range = f"{esp_min} / {esp_max}" if esp_min or esp_max else row.get("esp_status", "")
        row_html.append(
            "<tr>"
            f"<td><strong>{esc(row.get('label', ''))}</strong><br><span>{esc(row.get('name', ''))}</span></td>"
            f"<td><code>{esc(row.get('smiles', ''))}</code></td>"
            f"<td>{esc(row.get('formula', ''))}</td>"
            f"<td>{esc(row.get('HOMO_eV', ''))}</td>"
            f"<td>{esc(row.get('LUMO_eV', ''))}</td>"
            f"<td>{esc(row.get('gap_eV', ''))}</td>"
            f"<td>{esc(row.get('dipole_moment_debye', ''))}</td>"
            f"<td>{esc(row.get('imag_freq_count', ''))}</td>"
            f"<td>{esc(esp_range)}</td>"
            f"<td>{esc(row.get('esp_variance_kcal2_mol2', ''))}</td>"
            f"<td>{esc(row.get('volume_ang3', ''))}</td>"
            "</tr>"
        )

    return f"""
  <section class="benchmark" aria-label="{esc(text["benchmark_title"])}">
    <div class="section-head">
      <h2>{esc(text["benchmark_title"])}</h2>
      <p>{esc(text["benchmark_note"])}</p>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>{esc(text["benchmark_solvent"])}</th>
            <th>SMILES</th>
            <th>{esc(text["formula"])}</th>
            <th>HOMO<br>eV</th>
            <th>LUMO<br>eV</th>
            <th>gap<br>eV</th>
            <th>{esc(text["benchmark_dipole"])}<br>D</th>
            <th>{esc(text["benchmark_imag"])}</th>
            <th>{esc(text["benchmark_esp_range"])}<br>kcal/mol</th>
            <th>{esc(text["benchmark_esp_var"])}<br>kcal2/mol2</th>
            <th>{esc(text["benchmark_volume"])}<br>A3</th>
          </tr>
        </thead>
        <tbody>{''.join(row_html)}</tbody>
      </table>
    </div>
  </section>
"""


def score_anchor_html(text: dict[str, Any], esc: Any) -> str:
    anchors = text["score_anchors"]
    anchor_html = "".join(
        f"<div><strong>{esc(score)}</strong><span>{esc(description)}</span></div>"
        for score, description in anchors
    )
    return f"""
  <section class="score-guide" aria-label="{esc(text["score_anchor_title"])}">
    <div class="section-head">
      <h2>{esc(text["score_anchor_title"])}</h2>
      <p>{esc(text["score_anchor_note"])}</p>
    </div>
    <div class="anchors">{anchor_html}</div>
  </section>
"""


def write_visual_html(
    path: Path,
    blind_rows: list[dict[str, Any]],
    private_rows: list[dict[str, Any]],
    availability_by_candidate: dict[str, dict[str, str]],
    packet_id: str,
    image_timeout_sec: int = 20,
    image_fetcher: Any | None = None,
    language: str = "en",
    solvent_benchmarks: list[dict[str, str]] | None = None,
    image_cache_by_blind: dict[str, str] | None = None,
) -> dict[str, Any]:
    private_by_blind = {str(row.get("blind_id", "")): row for row in private_rows}
    fetcher = image_fetcher or (lambda cid: pubchem_png_data_uri(cid, timeout_sec=image_timeout_sec))
    image_data: dict[str, str] = {}
    image_errors: list[dict[str, str]] = []
    cached_image_rows = 0
    for row in blind_rows:
        blind_id = str(row.get("blind_id", ""))
        cached_image = (image_cache_by_blind or {}).get(blind_id, "")
        if cached_image:
            image_data[blind_id] = cached_image
            cached_image_rows += 1
            continue
        candidate_id = str(private_by_blind.get(blind_id, {}).get("candidate_id", ""))
        cid = str(availability_by_candidate.get(candidate_id, {}).get("pubchem_cid", ""))
        if not cid:
            image_errors.append({"blind_id": blind_id, "error": "missing_pubchem_cid"})
            continue
        try:
            image_data[blind_id] = fetcher(cid)
        except Exception as exc:
            image_errors.append({"blind_id": blind_id, "error": f"{type(exc).__name__}: {exc}"})

    def esc(value: Any) -> str:
        return html_lib.escape(str(value if value is not None else ""))

    text = visual_html_text(language)
    benchmark_section = solvent_benchmark_html(solvent_benchmarks or [], text, esc)
    score_anchor_section = score_anchor_html(text, esc)
    cards: list[str] = []
    for row in blind_rows:
        blind_id = str(row.get("blind_id", ""))
        candidate_id = str(private_by_blind.get(blind_id, {}).get("candidate_id", ""))
        cas_numbers = availability_by_candidate.get(candidate_id, {}).get("cas_numbers", "")
        cas_text = cas_numbers if cas_numbers else text["not_found"]
        image_src = image_data.get(blind_id, "")
        image_html = (
            f'<img class="structure" alt="{esc(text["structure_alt"])} {esc(blind_id)}" src="{image_src}">'
            if image_src
            else f'<div class="structure missing">{esc(text["no_image"])}</div>'
        )
        cards.append(
            f"""
            <section class="card" data-blind-id="{esc(blind_id)}">
              <header>
                <h2>{esc(blind_id)}</h2>
                <div class="family">{esc(row.get("structural_family", ""))}</div>
              </header>
              <div class="body">
                <div class="image">{image_html}</div>
                <div class="facts">
                  <div><span>CAS</span>{esc(cas_text)}</div>
                  <div><span>SMILES</span><code>{esc(row.get("smiles", ""))}</code></div>
                  <div><span>{esc(text["formula"])}</span>{esc(row.get("formula", ""))}</div>
                  <div><span>{esc(text["mw_heavy"])}</span>{esc(row.get("mw", ""))} / {esc(row.get("n_heavy_atoms", ""))}</div>
                  <div><span>F/O/N/S</span>{esc(row.get("n_fluorine", ""))}/{esc(row.get("n_oxygen", ""))}/{esc(row.get("n_nitrogen", ""))}/{esc(row.get("n_sulfur", ""))}</div>
                  <div><span>HOMO / LUMO / gap</span>{esc(row.get("dft_HOMO_eV", ""))} / {esc(row.get("dft_LUMO_eV", ""))} / {esc(row.get("dft_gap_eV", ""))}</div>
                  <div><span>ESP min / max</span>{esc(row.get("dft_esp_min_kcal_mol", ""))} / {esc(row.get("dft_esp_max_kcal_mol", ""))}</div>
                  <div><span>{esc(text["dipole_volume"])}</span>{esc(row.get("dft_dipole_moment_debye", ""))} / {esc(row.get("dft_volume_ang3", ""))}</div>
                </div>
              </div>
              <fieldset class="score-grid" aria-label="{esc(text["score_aria"])} {esc(blind_id)}">
                {score_input_html(blind_id, "structure", text["structure"])}
                {score_input_html(blind_id, "additive", text["additive"])}
                {score_input_html(blind_id, "interface", text["interface"])}
                {score_input_html(blind_id, "safety", text["safety"])}
                {score_input_html(blind_id, "synthesis", text["synthesis"])}
                {score_input_html(blind_id, "overall", text["overall"])}
                <label class="score-field decision">
                  <span>{esc(text["decision"])}</span>
                  <select data-field="decision" aria-label="{esc(text["decision"])} {esc(blind_id)}">
                    <option value=""></option>
                    <option value="keep">{esc(text["keep"])}</option>
                    <option value="uncertain">{esc(text["uncertain"])}</option>
                    <option value="reject">{esc(text["reject"])}</option>
                  </select>
                </label>
              </fieldset>
              <label class="comments">
                <span>{esc(text["comments"])}</span>
                <textarea data-field="comments" rows="3" aria-label="{esc(text["comments"])} {esc(blind_id)}"></textarea>
              </label>
            </section>
            """
        )

    html_text = f"""<!doctype html>
<html lang="{esc(text["lang"])}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(text["title"])} {esc(packet_id)}</title>
  <style>
    :root {{
      color: #17202a;
      background: #f6f7f9;
      font-family: Arial, Helvetica, sans-serif;
    }}
    body {{
      margin: 0;
      padding: 24px 20px;
      background: #f6f7f9;
    }}
    .intro {{
      max-width: 1120px;
      margin: 0 auto 18px auto;
    }}
    h1 {{
      margin: 0 0 8px 0;
      font-size: 24px;
      letter-spacing: 0;
    }}
    .note {{
      color: #4c5967;
      font-size: 14px;
      line-height: 1.45;
    }}
    .toolbar {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 14px;
    }}
    button {{
      appearance: none;
      border: 1px solid #b8c1ce;
      border-radius: 6px;
      background: #fff;
      color: #17202a;
      padding: 8px 11px;
      font-size: 13px;
      cursor: pointer;
    }}
    button:hover {{
      background: #f1f4f8;
    }}
    .save-note {{
      margin-top: 8px;
    }}
    .section-head {{
      max-width: 1120px;
      margin: 0 auto 8px auto;
    }}
    .section-head h2 {{
      margin: 0 0 4px 0;
      font-size: 17px;
      letter-spacing: 0;
    }}
    .section-head p {{
      margin: 0;
      color: #4c5967;
      font-size: 13px;
      line-height: 1.45;
    }}
    .benchmark,
    .score-guide {{
      max-width: 1120px;
      margin: 0 auto 16px auto;
    }}
    .table-wrap {{
      overflow-x: auto;
      border: 1px solid #d9dee7;
      border-radius: 8px;
      background: #fff;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      min-width: 1040px;
      font-size: 12px;
    }}
    th,
    td {{
      padding: 8px 9px;
      border-bottom: 1px solid #edf0f4;
      text-align: left;
      vertical-align: top;
    }}
    th {{
      background: #eef2f7;
      color: #334155;
      font-weight: 700;
    }}
    td span {{
      color: #6b7684;
      font-size: 11px;
    }}
    .anchors {{
      display: grid;
      grid-template-columns: repeat(5, minmax(0, 1fr));
      gap: 8px;
    }}
    .anchors div {{
      background: #fff;
      border: 1px solid #d9dee7;
      border-radius: 8px;
      padding: 9px 10px;
      min-width: 0;
    }}
    .anchors strong {{
      display: block;
      color: #17202a;
      font-size: 16px;
      margin-bottom: 3px;
    }}
    .anchors span {{
      display: block;
      color: #334155;
      font-size: 12px;
      line-height: 1.35;
    }}
    .rubric {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 8px;
      max-width: 1120px;
      margin: 0 auto 16px auto;
      color: #334155;
      font-size: 12px;
      line-height: 1.4;
    }}
    .rubric div {{
      background: #fff;
      border: 1px solid #d9dee7;
      border-radius: 8px;
      padding: 9px 10px;
    }}
    .rubric strong {{
      color: #17202a;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(520px, 1fr));
      gap: 16px;
      max-width: 1320px;
      margin: 0 auto;
    }}
    .card {{
      background: white;
      border: 1px solid #d9dee7;
      border-radius: 8px;
      padding: 14px;
      break-inside: avoid;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.06);
      overflow: hidden;
    }}
    header {{
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      gap: 12px;
      border-bottom: 1px solid #edf0f4;
      padding-bottom: 8px;
      margin-bottom: 10px;
    }}
    h2 {{
      margin: 0;
      font-size: 18px;
      letter-spacing: 0;
    }}
    .family {{
      color: #4c5967;
      font-size: 13px;
      text-transform: uppercase;
    }}
    .body {{
      display: grid;
      grid-template-columns: 170px 1fr;
      gap: 14px;
      align-items: start;
    }}
    .structure {{
      width: 160px;
      height: 160px;
      object-fit: contain;
      border: 1px solid #e4e8ef;
      border-radius: 6px;
      background: white;
    }}
    .missing {{
      display: flex;
      align-items: center;
      justify-content: center;
      color: #7a8694;
      font-size: 13px;
    }}
    .facts {{
      display: grid;
      gap: 6px;
      font-size: 13px;
      line-height: 1.35;
    }}
    .facts span {{
      display: block;
      color: #6b7684;
      font-size: 11px;
      text-transform: uppercase;
      margin-bottom: 1px;
    }}
    code {{
      white-space: normal;
      overflow-wrap: anywhere;
      font-family: Consolas, Menlo, monospace;
      font-size: 12px;
    }}
    .score-grid {{
      margin-top: 14px;
      border: 0;
      padding: 0;
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 10px;
    }}
    .score-field {{
      display: grid;
      gap: 5px;
      font-size: 12px;
      color: #465263;
      min-width: 0;
    }}
    .score-field span {{
      min-height: 18px;
      display: flex;
      align-items: center;
      font-weight: 600;
      line-height: 1.2;
      overflow-wrap: anywhere;
    }}
    input,
    select,
    textarea {{
      width: 100%;
      box-sizing: border-box;
      border: 1px solid #cfd7e3;
      border-radius: 6px;
      background: white;
      color: #17202a;
      font: inherit;
    }}
    input,
    select {{
      height: 34px;
      padding: 6px 8px;
    }}
    input[type="number"] {{
      text-align: center;
    }}
    .comments {{
      margin-top: 12px;
      display: grid;
      gap: 5px;
      color: #465263;
      font-size: 12px;
      font-weight: 600;
    }}
    textarea {{
      min-height: 68px;
      padding: 8px;
      resize: vertical;
      font-size: 13px;
    }}
    @media print {{
      body {{ background: white; padding: 12px; }}
      .grid {{ display: block; }}
      .toolbar {{ display: none; }}
      .card {{ box-shadow: none; margin-bottom: 12px; page-break-inside: avoid; }}
    }}
    @media (max-width: 1120px) {{
      .grid {{ grid-template-columns: 1fr; }}
      .card {{ max-width: 760px; margin: 0 auto; width: 100%; box-sizing: border-box; }}
    }}
    @media (max-width: 760px) {{
      body {{ padding: 16px 12px; }}
      .body {{ grid-template-columns: 1fr; }}
      .structure {{ width: 180px; height: 180px; }}
      .score-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
      .score-field.decision {{ grid-column: 1 / -1; }}
      .rubric {{ grid-template-columns: 1fr; }}
      .anchors {{ grid-template-columns: 1fr; }}
    }}
    @media (max-width: 430px) {{
      .score-grid {{ grid-template-columns: 1fr; }}
      header {{ align-items: start; flex-direction: column; gap: 4px; }}
    }}
  </style>
</head>
<body>
  <div class="intro">
    <h1>{esc(text["title"])}: {esc(packet_id)}</h1>
    <div class="note">{esc(text["objective"])}</div>
    <div class="note">{esc(text["hidden_note"])}</div>
    <div class="toolbar">
      <button type="button" id="exportCsv">{esc(text["export_csv"])}</button>
      <button type="button" id="exportHtml">{esc(text["export_html"])}</button>
      <button type="button" id="clearScores">{esc(text["clear_scores"])}</button>
    </div>
    <div class="note save-note">{esc(text["save_note"])}</div>
  </div>
  <section class="rubric" aria-label="{esc(text["rubric_title"])}">
    {''.join(f"<div><strong>{esc(item[0])}</strong><br>{esc(item[1])}</div>" for item in text["rubric"])}
  </section>
  {score_anchor_section}
  {benchmark_section}
  <main class="grid">
    {''.join(cards)}
  </main>
  <script id="embeddedReviewState" type="application/json">{{}}</script>
  <script>
    const storageKey = "blind_review_scores::{esc(packet_id)}::{esc(text["lang"])}";
    const fields = ["structure","additive","interface","safety","synthesis","overall","decision","comments"];
    function loadEmbeddedState() {{
      const node = document.getElementById("embeddedReviewState");
      try {{ return JSON.parse(node.textContent || "{{}}"); }}
      catch (_) {{ return {{}}; }}
    }}
    function loadState() {{
      const embedded = loadEmbeddedState();
      try {{
        const raw = localStorage.getItem(storageKey);
        if (raw !== null) {{
          const stored = JSON.parse(raw || "{{}}");
          if (stored && stored.__cleared) return {{}};
          return stored;
        }}
        return embedded;
      }}
      catch (_) {{ return embedded; }}
    }}
    function saveState(state) {{
      localStorage.setItem(storageKey, JSON.stringify(state));
    }}
    function syncFromStorage() {{
      const state = loadState();
      document.querySelectorAll(".card").forEach(card => {{
        const blindId = card.dataset.blindId;
        const row = state[blindId] || {{}};
        card.querySelectorAll("[data-field]").forEach(input => {{
          if (Object.prototype.hasOwnProperty.call(row, input.dataset.field)) {{
            input.value = row[input.dataset.field] || "";
          }}
        }});
      }});
    }}
    function clearPageFields() {{
      document.querySelectorAll("[data-field]").forEach(input => {{
        input.value = "";
      }});
    }}
    function updateField(event) {{
      const input = event.target;
      const card = input.closest(".card");
      if (!card || !input.dataset.field) return;
      const state = loadState();
      const blindId = card.dataset.blindId;
      state[blindId] = state[blindId] || {{}};
      state[blindId][input.dataset.field] = input.value;
      saveState(state);
    }}
    function collectRowsFromDom() {{
      const state = {{}};
      const rows = [];
      document.querySelectorAll(".card").forEach(card => {{
        const blindId = card.dataset.blindId;
        const row = {{}};
        card.querySelectorAll("[data-field]").forEach(input => {{
          row[input.dataset.field] = input.value || "";
        }});
        state[blindId] = row;
        rows.push({{ blind_id: blindId, ...row }});
      }});
      saveState(state);
      return rows;
    }}
    function csvEscape(value) {{
      const text = String(value || "").replace(/[\\r\\n]+/g, " ");
      return '"' + text.replaceAll('"', '""') + '"';
    }}
    function downloadTextFile(content, filename, type) {{
      const blob = new Blob([content], {{ type }});
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    }}
    function exportCsv() {{
      const rows = collectRowsFromDom();
      const header = ["blind_id", ...fields];
      const lines = [header.map(csvEscape).join(",")];
      rows.forEach(row => {{
        lines.push([row.blind_id, ...fields.map(field => row[field] || "")].map(csvEscape).join(","));
      }});
      downloadTextFile("\\ufeff" + lines.join("\\n") + "\\n", "{esc(packet_id)}_scores.csv", "text/csv;charset=utf-8");
    }}
    function applyCurrentValuesToHtmlDefaults() {{
      document.querySelectorAll("[data-field]").forEach(input => {{
        if (input.tagName === "TEXTAREA") {{
          input.textContent = input.value || "";
        }} else if (input.tagName === "SELECT") {{
          Array.from(input.options).forEach(option => {{
            if (option.value === input.value) {{
              option.setAttribute("selected", "selected");
            }} else {{
              option.removeAttribute("selected");
            }}
          }});
        }} else {{
          input.setAttribute("value", input.value || "");
        }}
      }});
    }}
    function exportHtmlSnapshot() {{
      collectRowsFromDom();
      const state = loadState();
      const embedded = document.getElementById("embeddedReviewState");
      embedded.textContent = JSON.stringify(state).replaceAll("<", "\\u003c");
      applyCurrentValuesToHtmlDefaults();
      const html = "<!doctype html>\\n" + document.documentElement.outerHTML;
      downloadTextFile(html, "{esc(packet_id)}_filled.html", "text/html;charset=utf-8");
    }}
    function clearScores() {{
      if (confirm("{esc(text["clear_confirm"])}")) {{
        localStorage.setItem(storageKey, JSON.stringify({{ "__cleared": true }}));
        document.getElementById("embeddedReviewState").textContent = "{{}}";
        clearPageFields();
      }}
    }}
    document.addEventListener("input", updateField);
    document.addEventListener("change", updateField);
    document.getElementById("exportCsv").addEventListener("click", exportCsv);
    document.getElementById("exportHtml").addEventListener("click", exportHtmlSnapshot);
    document.getElementById("clearScores").addEventListener("click", clearScores);
    syncFromStorage();
  </script>
</body>
</html>
"""
    filesystem_path(path.parent).mkdir(parents=True, exist_ok=True)
    filesystem_path(path).write_text(html_text, encoding="utf-8")
    return {
        "visual_html": portable_path(path),
        "image_rows": len(image_data),
        "cached_image_rows": cached_image_rows,
        "image_errors": image_errors,
    }


def score_input_html(blind_id: str, field: str, label: str) -> str:
    safe_id = html_lib.escape(f"{blind_id}_{field}")
    safe_label = html_lib.escape(label)
    safe_field = html_lib.escape(field)
    return (
        '<label class="score-field">'
        f'<span>{safe_label}</span>'
        f'<input id="{safe_id}" data-field="{safe_field}" type="number" min="1" max="5" step="1" '
        f'inputmode="numeric" aria-label="{safe_label} {html_lib.escape(blind_id)}">'
        "</label>"
    )


def visual_html_text(language: str) -> dict[str, Any]:
    if language == "zh":
        return {
            "lang": "zh-CN",
            "title": "盲审评分包",
            "objective": "目标：筛选适合长寿命锂金属电池的低剂量电解液添加剂，优先考虑界面成膜潜力、电化学稳定性、安全性和后续实验可行性。",
            "hidden_note": "分子内部编号、模型来源、LLM 分数、排序和数据来源信息均已隐藏。PubChem 2D 结构图仅用于辅助直观判断。",
            "export_csv": "导出评分 CSV",
            "export_html": "导出已填写 HTML",
            "clear_scores": "清空本页填写",
            "clear_confirm": "确定清空本页已保存的评分吗？",
            "save_note": "填写会自动暂存在本浏览器中；CSV 是后续统计的主交付格式，HTML 快照可作为可读备份。",
            "rubric_title": "评分说明",
            "rubric": [
                ("Structure 结构合理性", "结构是否稳定、简洁、无明显高反应性或不合理官能团；可参考常用溶剂的 HOMO/LUMO/gap 和偶极矩量级。"),
                ("Additive 添加剂适配性", "是否像低剂量添加剂，而不是主要溶剂或明显无关分子。"),
                ("Interface 界面潜力", "是否可能参与有益 SEI/CEI 形成或改善 Li 金属界面；关注电子性质、极性和可能的优先还原/成膜能力。"),
                ("Safety 安全/副反应风险", "是否避免明显毒性、腐蚀性、过强反应性或处理风险。"),
                ("Synthesis/Purchase 购买/合成可行性", "请帮助核查真实购买难度：国内外供应商、CAS、库存、纯度、价格、交期、危化/进口限制；不要只根据自动化可得性分数判断。"),
                ("Overall 综合优先级", "综合科学价值、实验可行性和进入下一轮采购/实验的优先级。"),
            ],
            "score_anchor_title": "1-5 分锚点",
            "score_anchor_note": "每个评分项都用同一套 1-5 分逻辑；若信息不足，请给保守分并在评论中说明。",
            "score_anchors": [
                ("5", "非常适合；证据充分，明显优先。购买项表示可直接、很容易购买。"),
                ("4", "较好；有少量不确定性。购买项表示有渠道，但可能需要询价、订制或流程稍复杂。"),
                ("3", "中等；有潜力但疑问明显，需要进一步确认。购买项表示可能可买但渠道、交期或成本不确定。"),
                ("2", "偏弱；主要证据不足或存在较大风险。购买项表示很难买，可能需要合成或特殊渠道。"),
                ("1", "不推荐；明显不合适或风险不可接受。购买项表示基本不可购买/不可行。"),
            ],
            "benchmark_title": "EC/DMC/EMC 溶剂基准",
            "benchmark_note": "这些基准用同一 AutoDFT 方法计算，用于给候选分子的 HOMO、LUMO、gap、偶极矩和 ESP 提供量级参照。EC 已用 fresh opt+freq 结果替换；EC、DMC、EMC 均已完成 opt/SP/ESP，且当前均无虚频。",
            "benchmark_solvent": "溶剂",
            "benchmark_dipole": "偶极矩",
            "benchmark_imag": "虚频数",
            "benchmark_esp_range": "ESP 最小/最大",
            "benchmark_esp_var": "ESP 方差",
            "benchmark_volume": "体积",
            "not_found": "未找到",
            "no_image": "无 PubChem 图片",
            "structure_alt": "2D 结构图",
            "formula": "分子式",
            "mw_heavy": "分子量 / 重原子数",
            "dipole_volume": "偶极矩 / 体积",
            "score_aria": "评分",
            "structure": "Structure",
            "additive": "Additive",
            "interface": "Interface",
            "safety": "Safety",
            "synthesis": "Synthesis",
            "overall": "Overall",
            "decision": "Decision",
            "keep": "保留",
            "uncertain": "不确定",
            "reject": "淘汰",
            "comments": "评论",
        }
    return {
        "lang": "en",
        "title": "Blind Review Packet",
        "objective": "Objective: prioritize low-dose electrolyte additives for long-life lithium-metal batteries, with emphasis on interphase-forming potential, electrochemical stability, safety, and experimental feasibility.",
        "hidden_note": "Molecule internal IDs, model membership, LLM scores, ranks, and provenance fields are hidden. PubChem 2D images are embedded for visual inspection only.",
        "export_csv": "Export scores CSV",
        "export_html": "Export filled HTML",
        "clear_scores": "Clear saved entries",
        "clear_confirm": "Clear the saved scores on this page?",
        "save_note": "Entries are auto-saved in this browser. CSV is the main handoff for analysis; the filled HTML snapshot is a readable backup.",
        "rubric_title": "Scoring rubric",
        "rubric": [
            ("Structure", "Chemical reasonableness, stability, compactness, and absence of obvious problematic motifs; use the solvent DFT baselines as scale references."),
            ("Additive", "Fit as a low-dose additive rather than a bulk solvent or irrelevant molecule."),
            ("Interface", "Plausible contribution to beneficial SEI/CEI formation or Li-metal interphase control; consider electronic properties, polarity, and likely reduction/film-forming behavior."),
            ("Safety", "Avoids obvious toxicity, corrosivity, excessive reactivity, or handling concerns."),
            ("Synthesis/Purchase", "Please help verify real purchase difficulty: supplier route, CAS, stock, purity, price, lead time, and hazard/import constraints."),
            ("Overall", "Integrated priority for procurement or next-round experimental consideration."),
        ],
        "score_anchor_title": "1-5 score anchors",
        "score_anchor_note": "Use the same 1-5 logic for every score field. If evidence is incomplete, score conservatively and explain in comments.",
        "score_anchors": [
            ("5", "Excellent fit with strong evidence. For purchase: easy direct purchase."),
            ("4", "Good fit with minor uncertainty. For purchase: supplier route exists, but may need inquiry, custom order, or extra process."),
            ("3", "Moderate potential with clear questions. For purchase: possibly available, but route, lead time, or cost is uncertain."),
            ("2", "Weak fit or substantial risk. For purchase: difficult to obtain; likely synthesis or special route needed."),
            ("1", "Not recommended or unacceptable risk. For purchase: effectively unavailable or impractical."),
        ],
        "benchmark_title": "EC/DMC/EMC solvent baselines",
        "benchmark_note": "These baselines were calculated with the same AutoDFT method to provide scale references for HOMO, LUMO, gap, dipole moment, and ESP. EC has been replaced with the fresh opt+freq result; EC, DMC, and EMC are complete for opt/SP/ESP and currently have no imaginary frequencies.",
        "benchmark_solvent": "Solvent",
        "benchmark_dipole": "Dipole",
        "benchmark_imag": "imag. freq.",
        "benchmark_esp_range": "ESP min / max",
        "benchmark_esp_var": "ESP variance",
        "benchmark_volume": "Volume",
        "not_found": "not found",
        "no_image": "No PubChem image",
        "structure_alt": "2D structure",
        "formula": "Formula",
        "mw_heavy": "MW / heavy atoms",
        "dipole_volume": "Dipole / volume",
        "score_aria": "Scores",
        "structure": "Structure",
        "additive": "Additive",
        "interface": "Interface",
        "safety": "Safety",
        "synthesis": "Synthesis",
        "overall": "Overall",
        "decision": "Decision",
        "keep": "keep",
        "uncertain": "uncertain",
        "reject": "reject",
        "comments": "Comments",
    }


def write_readme(path: Path, manifest: dict[str, Any], model_counts: dict[str, int]) -> None:
    mode_label = "availability pool" if manifest["mode"] == "pool" else "review draft"
    has_availability = bool(manifest.get("availability_csv"))
    lines = [
        f"# Model Benchmark {mode_label}: {manifest['packet_id']}",
        "",
        "This directory is part of the per-model benchmark workflow.",
        "",
        "## Status",
        "",
        "- No LLM/provider API calls were made to create this package.",
    ]
    if has_availability:
        lines.extend(
            [
                "- Automated commercial-availability annotations were supplied and used in ranking.",
                "- Availability scores are conservative catalog/supplier evidence, not confirmed stock, price, purity, or delivery time.",
                "- Do not treat this package as a purchase list until manual supplier confirmation and user approval are complete.",
            ]
        )
    else:
        lines.extend(
            [
                "- Commercial availability is pending because no annotation CSV was supplied.",
                "- Rows without availability annotations use model-only ranking and set `availability_weight_applied=no`.",
                "- Do not treat this package as a locked final purchase list until procurement annotations are filled and the user approves the final packet.",
            ]
        )
    lines.extend(
        [
            f"- Availability-weighted per-model rows: {manifest['availability_weighted_rows']}/{manifest['per_model_rows']}.",
            f"- Availability-pending per-model rows: {manifest['availability_pending_rows']}.",
            "",
            "## Counts",
            "",
        ]
    )
    if manifest["mode"] == "review":
        lines.append(f"- Deduplicated blind review rows: {manifest['blind_rows']}.")
    lines.extend(
        [
            f"- Mode: `{manifest['mode']}`.",
            f"- Per-model shortlist rows: {manifest['per_model_rows']}.",
            f"- Deduplicated availability rows: {manifest['availability_rows']}.",
            "",
            "| model | rows |",
            "| --- | ---: |",
        ]
    )
    for model in manifest["models"]:
        lines.append(f"| {model} | {model_counts.get(model, 0)} |")
    availability_file_note = (
        "- `availability_template.csv`: deduplicated availability summary for the selected rows."
        if has_availability
        else "- `availability_template.csv`: procurement annotation template; fill this before final weighted selection."
    )
    lines.extend(
        [
        "",
        "## Files",
        "",
            "- `per_model_topn.csv`: model-specific top candidates with model and score fields.",
            availability_file_note,
            "- `manifest.json`: reproducibility metadata.",
        ]
    )
    if manifest["mode"] == "review":
        lines.extend(
            [
                "- `blind_packet_draft.csv` and `blind_packet_draft.md`: expert-facing blinded packet.",
                "- `blind_packet_visual.html`: editable English expert packet with embedded 2D structure images, when generated.",
                "- `blind_packet_visual_zh.html`: editable Chinese expert packet with embedded 2D structure images, when generated.",
                "- Visual HTML forms save entries in the browser's local storage and can export a score CSV.",
                "  CSV is the durable analysis handoff; filled HTML snapshot export is a readable backup.",
                "  Browser-local autosave depends on the same browser and the same local file path.",
                "- `solvent_benchmarks.csv`: EC/DMC/EMC AutoDFT baseline summary shown at the top of the visual HTML packet, when present.",
                "- `private_map.csv`: blind ID to molecule and private provenance map.",
                "- `model_membership_map.csv`: blind ID to source model rows for benchmark back-fill.",
            ]
        )
    lines.append("")
    filesystem_path(path.parent).mkdir(parents=True, exist_ok=True)
    filesystem_path(path).write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=DEFAULT_RUN_ID)
    parser.add_argument("--selection-records", type=Path, default=DEFAULT_SELECTION_RECORDS)
    parser.add_argument("--molecule-summary", type=Path, default=DEFAULT_MOLECULE_SUMMARY)
    parser.add_argument("--availability-csv", type=Path, default=None)
    parser.add_argument(
        "--pool-csv",
        type=Path,
        default=None,
        help="optional per_model_topn.csv used to restrict review ranking to a prebuilt top-N pool",
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--models", nargs="*", default=list(DEFAULT_MODELS))
    parser.add_argument("--top-per-model", type=int, default=200)
    parser.add_argument("--seed", type=int, default=20260618)
    parser.add_argument("--availability-weight", type=float, default=0.30)
    parser.add_argument("--visual-html", action="store_true", help="write an expert-facing HTML packet with embedded PubChem 2D images")
    parser.add_argument("--image-timeout-sec", type=int, default=20)
    parser.add_argument(
        "--image-cache-html",
        type=Path,
        default=None,
        help="optional existing visual packet used as a blind_id-to-image cache before fetching PubChem images",
    )
    parser.add_argument(
        "--solvent-benchmark-csv",
        type=Path,
        default=DEFAULT_SOLVENT_BENCHMARK_CSV,
        help="optional EC/DMC/EMC benchmark summary CSV shown in visual HTML packets",
    )
    parser.add_argument(
        "--mode",
        choices=("pool", "review"),
        default="pool",
        help="pool writes top-N and availability template only; review also writes blinded expert packet files.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.top_per_model <= 0:
        raise ValueError("--top-per-model must be positive")
    if not 0.0 <= args.availability_weight <= 1.0:
        raise ValueError("--availability-weight must be between 0 and 1")

    selection_records = read_csv_rows(args.selection_records)
    summary_by_candidate = load_summary_by_candidate(args.molecule_summary)
    availability_by_candidate = load_availability_by_candidate(args.availability_csv)
    allowed_model_candidates = load_allowed_model_candidates(args.pool_csv)
    solvent_benchmarks = read_optional_csv_rows(args.solvent_benchmark_csv)
    image_cache_by_blind = load_visual_image_cache(args.image_cache_html) if args.visual_html else {}
    per_model_rows = rank_model_candidates(
        selection_records,
        summary_by_candidate,
        args.models,
        args.top_per_model,
        availability_by_candidate,
        availability_weight=args.availability_weight,
        allowed_model_candidates=allowed_model_candidates,
    )
    if not per_model_rows:
        raise ValueError("no per-model shortlist rows were generated")
    availability_rows = build_availability_template(per_model_rows, summary_by_candidate)
    blind_rows: list[dict[str, Any]] = []
    private_rows: list[dict[str, Any]] = []
    membership_rows: list[dict[str, Any]] = []
    visual_summary: dict[str, Any] = {}
    if args.mode == "review":
        blind_rows, private_rows, membership_rows = build_blind_review_rows(
            per_model_rows,
            summary_by_candidate,
            seed=args.seed,
        )
    model_counts = {model: sum(1 for row in per_model_rows if row["model_tag"] == model) for model in args.models}
    rows_with_availability = sum(1 for row in per_model_rows if row.get("availability_weight_applied") == "yes")
    pending_availability = len(per_model_rows) - rows_with_availability

    manifest = {
        "packet_id": args.output_dir.name,
        "run_id": args.run_id,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "selection_records": portable_path(args.selection_records),
        "molecule_summary": portable_path(args.molecule_summary),
        "availability_csv": portable_path(args.availability_csv) if args.availability_csv else None,
        "pool_csv": portable_path(args.pool_csv) if args.pool_csv else None,
        "solvent_benchmark_csv": portable_path(args.solvent_benchmark_csv) if solvent_benchmarks else None,
        "sources": {
            "selection_records": artifact_record(args.selection_records),
            "molecule_summary": artifact_record(args.molecule_summary),
            "availability_csv": artifact_record(args.availability_csv),
            "pool_csv": artifact_record(args.pool_csv),
            "solvent_benchmark_csv": artifact_record(args.solvent_benchmark_csv) if solvent_benchmarks else None,
            "image_cache_html": artifact_record(args.image_cache_html),
        },
        "models": list(args.models),
        "mode": args.mode,
        "top_per_model": args.top_per_model,
        "seed": args.seed,
        "availability_weight": args.availability_weight,
        "visual_html_requested": bool(args.visual_html),
        "image_cache_html": portable_path(args.image_cache_html) if args.image_cache_html else None,
        "ranking_rule": (
            "Within each model, eligible non-control nominations are ranked by combined_score_0to100. "
            "When availability_score_0to5 is missing, combined_score equals the model-only score. "
            "Model-only score = 0.70*llm_score_0to100 + 0.20*normalized_rank_score*100 + 0.10*confidence*100."
        ),
        "pool_policy": (
            "When pool_csv is supplied, review-mode rankings are restricted to those model/candidate pairs before "
            "availability weighting is applied."
        ),
        "availability_policy": (
            "Commercial availability is never inferred. Missing availability annotations remain blank and pending."
        ),
        "per_model_rows": len(per_model_rows),
        "availability_rows": len(availability_rows),
        "blind_rows": len(blind_rows),
        "membership_rows": len(membership_rows),
        "availability_weighted_rows": rows_with_availability,
        "availability_pending_rows": pending_availability,
        "visual_html": {},
        "outputs": {
            "per_model_topn": portable_path(args.output_dir / "per_model_topn.csv"),
            "availability_template": portable_path(args.output_dir / "availability_template.csv"),
            "readme": portable_path(args.output_dir / "README.md"),
        },
    }
    if args.mode == "review":
        if args.visual_html:
            manifest["outputs"]["blind_packet_visual_html"] = portable_path(args.output_dir / "blind_packet_visual.html")
            manifest["outputs"]["blind_packet_visual_html_zh"] = portable_path(args.output_dir / "blind_packet_visual_zh.html")
        if solvent_benchmarks:
            manifest["outputs"]["solvent_benchmarks"] = portable_path(args.solvent_benchmark_csv)
        manifest["outputs"].update(
            {
                "blind_packet_draft_csv": portable_path(args.output_dir / "blind_packet_draft.csv"),
                "blind_packet_draft_md": portable_path(args.output_dir / "blind_packet_draft.md"),
                "private_map": portable_path(args.output_dir / "private_map.csv"),
                "model_membership_map": portable_path(args.output_dir / "model_membership_map.csv"),
            }
        )

    write_csv(args.output_dir / "per_model_topn.csv", per_model_rows, PER_MODEL_FIELDS)
    write_csv(args.output_dir / "availability_template.csv", availability_rows, AVAILABILITY_FIELDS)
    if args.mode == "review":
        write_csv(args.output_dir / "blind_packet_draft.csv", blind_rows, BLIND_FIELDS)
        write_blind_markdown(args.output_dir / "blind_packet_draft.md", blind_rows, args.output_dir.name)
        write_csv(args.output_dir / "private_map.csv", private_rows, PRIVATE_FIELDS)
        write_csv(args.output_dir / "model_membership_map.csv", membership_rows, MEMBERSHIP_FIELDS)
        if args.visual_html:
            visual_summary_en = write_visual_html(
                args.output_dir / "blind_packet_visual.html",
                blind_rows,
                private_rows,
                availability_by_candidate,
                args.output_dir.name,
                image_timeout_sec=args.image_timeout_sec,
                language="en",
                solvent_benchmarks=solvent_benchmarks,
                image_cache_by_blind=image_cache_by_blind,
            )
            visual_summary_zh = write_visual_html(
                args.output_dir / "blind_packet_visual_zh.html",
                blind_rows,
                private_rows,
                availability_by_candidate,
                args.output_dir.name,
                image_timeout_sec=args.image_timeout_sec,
                language="zh",
                solvent_benchmarks=solvent_benchmarks,
                image_cache_by_blind=image_cache_by_blind,
            )
            manifest["visual_html"] = {
                "en": visual_summary_en,
                "zh": visual_summary_zh,
            }
    write_readme(args.output_dir / "README.md", manifest, model_counts)
    manifest["output_sha256"] = {
        name: file_sha256(ROOT / path)
        for name, path in manifest["outputs"].items()
        if filesystem_path(ROOT / path).is_file()
    }
    write_json(args.output_dir / "manifest.json", manifest)

    print(
        "Wrote "
        f"{len(per_model_rows)} per-model rows and {len(availability_rows)} availability rows to {args.output_dir}"
    )
    if args.mode == "review":
        print(f"Wrote {len(blind_rows)} blind rows.")
    if pending_availability:
        print(f"Availability pending for {pending_availability}/{len(per_model_rows)} per-model rows.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
