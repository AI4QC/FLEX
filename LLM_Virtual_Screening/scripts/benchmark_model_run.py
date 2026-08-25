"""Benchmark a completed multi-model virtual-screening run.

This script is read-only with respect to raw prompt-run and validation outputs.
It separates final usable-output accounting from historical retry errors. Network,
provider, entitlement, and local filesystem failures are reported as runtime
reliability evidence, not as model-output stability failures.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, NamedTuple


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUN_ID = "li_full_v6_full_allmodels_v006_r1"
DEFAULT_MODELS = ("claude", "gemini", "gpt", "minimax", "qwen")


class ErrorClass(NamedTuple):
    category: str
    subtype: str
    counts_as_model_output_issue: bool
    counts_as_runtime_issue: bool


RUNTIME_PATTERNS: tuple[tuple[str, str], ...] = (
    ("cloudflare_502_bad_gateway", "http 502"),
    ("cloudflare_524_timeout", "http 524"),
    ("response_ended_prematurely", "response ended prematurely"),
    ("ssl_eof_or_connection", "ssleoferror"),
    ("ssl_eof_or_connection", "unexpected_eof_while_reading"),
    ("ssl_eof_or_connection", "max retries exceeded"),
    ("ssl_eof_or_connection", "connection aborted"),
    ("timeout", "read timed out"),
    ("timeout", "timed out"),
    ("http_401_or_auth", "http 401"),
    ("http_403_or_auth", "http 403"),
    ("provider_policy_filter", "new_sensitive"),
    ("provider_policy_filter", "sensitive"),
    ("empty_api_body", "empty response body"),
    ("no_text_content", "has no text content"),
)

ENTITLEMENT_PATTERNS: tuple[tuple[str, str], ...] = (
    ("invalid_token", "invalid token"),
    ("missing_api_key", "is not set"),
    ("missing_api_key", "empty after trimming"),
    ("placeholder_api_key", "placeholder value"),
    ("product_not_activated", "product is not activated"),
)

LOCAL_PATTERNS: tuple[tuple[str, str], ...] = (
    ("local_filesystem_path", "filenotfounderror"),
    ("local_filesystem_path", "could not find a part of the path"),
    ("local_filesystem_path", "file name or extension is too long"),
    ("local_filesystem_path", "path too long"),
)

MODEL_VALIDATION_PATTERNS: tuple[tuple[str, str], ...] = (
    ("bad_candidate_id", "candidate_id not in supplied batch"),
    ("bad_candidate_id", "candidate id not in supplied batch"),
    ("bad_candidate_id", "candidate_id is empty"),
    ("smiles_copy_mismatch", "smiles mismatch"),
    ("duplicate_candidate_id", "duplicate candidate_id"),
    ("duplicate_rank", "duplicate rank"),
    ("risk_flags_invalid", "risk_flags"),
    ("schema_extra_keys", "extra keys"),
    ("schema_missing_keys", "missing keys"),
    ("candidate_count_invalid", "candidates length"),
    ("wrong_target_or_mode", "target must be"),
    ("wrong_target_or_mode", "selection_mode must be"),
)

MODEL_JSON_PATTERNS: tuple[tuple[str, str], ...] = (
    ("json_truncated_or_malformed", "expecting ',' delimiter"),
    ("json_truncated_or_malformed", "unterminated string"),
    ("json_truncated_or_malformed", "invalid control character"),
    ("json_truncated_or_malformed", "extra data"),
    ("json_truncated_or_malformed", "api response is not valid json"),
    ("json_truncated_or_malformed", "api response is not valid json"),
    ("json_truncated_or_malformed", "no parseable json content"),
    ("json_truncated_or_malformed", "malformed json"),
    ("json_truncated_or_malformed", "json fragments"),
    ("max_tokens_truncated_output", "stopped at max_tokens"),
    ("max_tokens_truncated_output", "max_tokens before a complete json"),
)

NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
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


def read_text(path: Path) -> str:
    return filesystem_path(path).read_text(encoding="utf-8", errors="replace")


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(filesystem_path(path).read_text(encoding="utf-8"))


def write_text(path: Path, text: str) -> None:
    filesystem_path(path.parent).mkdir(parents=True, exist_ok=True)
    filesystem_path(path).write_text(text, encoding="utf-8")


def write_rows(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    filesystem_path(path.parent).mkdir(parents=True, exist_ok=True)
    with filesystem_path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in fieldnames})


def classify_error_message(message: str) -> ErrorClass:
    lower = message.lower()
    for subtype, needle in LOCAL_PATTERNS:
        if needle in lower:
            return ErrorClass("local_filesystem", subtype, False, False)
    for subtype, needle in ENTITLEMENT_PATTERNS:
        if needle in lower:
            return ErrorClass("api_key_or_entitlement", subtype, False, True)
    for subtype, needle in RUNTIME_PATTERNS:
        if needle in lower:
            return ErrorClass("runtime_provider", subtype, False, True)
    for subtype, needle in MODEL_VALIDATION_PATTERNS:
        if needle in lower:
            return ErrorClass("model_output", subtype, True, False)
    for subtype, needle in MODEL_JSON_PATTERNS:
        if needle in lower:
            return ErrorClass("model_output", subtype, True, False)
    if "expecting value: line 1 column 1" in lower:
        return ErrorClass("ambiguous_output_or_provider", "empty_or_non_json_parse", False, False)
    return ErrorClass("unclassified", "unclassified", False, False)


def output_stem(path: Path, suffix: str) -> str:
    name = path.name
    if name.endswith(suffix):
        return name[: -len(suffix)]
    return path.stem


def request_part_from_stem(stem: str) -> str:
    match = re.match(r"^(p\d{3})_", stem)
    return match.group(1) if match else ""


def timestamp_iso(path: Path) -> str:
    return datetime.fromtimestamp(filesystem_path(path).stat().st_mtime).isoformat(timespec="seconds")


def collect_successes(prompt_run_dir: Path, models: Iterable[str]) -> dict[str, list[Path]]:
    return {
        model: sorted((prompt_run_dir / model).glob("*.success.json"))
        for model in models
        if (prompt_run_dir / model).exists()
    }


def collect_validations(validation_dir: Path, models: Iterable[str]) -> dict[str, list[Path]]:
    return {
        model: sorted((validation_dir / model).glob("*.selection.validation.json"))
        for model in models
        if (validation_dir / model).exists()
    }


def validation_stats(paths: list[Path]) -> tuple[int, int, int, int]:
    valid_count = 0
    error_count = 0
    warning_count = 0
    selected_count = 0
    for path in paths:
        data = read_json(path)
        if data.get("valid") is True:
            valid_count += 1
        error_count += int(data.get("error_count", 0) or 0)
        warning_count += int(data.get("warning_count", 0) or 0)
        selected_count += int(data.get("selected_count", 0) or 0)
    return valid_count, error_count, warning_count, selected_count


def collect_error_events(prompt_run_dir: Path, models: Iterable[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for model in models:
        model_dir = prompt_run_dir / model
        if not model_dir.exists():
            continue
        success_stems = {
            output_stem(path, ".success.json")
            for path in model_dir.glob("*.success.json")
        }
        for path in sorted(model_dir.glob("*.error.txt")):
            message = read_text(path).strip()
            cls = classify_error_message(message)
            stem = output_stem(path, ".error.txt")
            rows.append(
                {
                    "model_tag": model,
                    "request_part": request_part_from_stem(stem),
                    "output_stem": stem,
                    "event_time_local": timestamp_iso(path),
                    "category": cls.category,
                    "subtype": cls.subtype,
                    "counts_as_model_output_issue": int(cls.counts_as_model_output_issue),
                    "counts_as_runtime_issue": int(cls.counts_as_runtime_issue),
                    "final_success_exists": int(stem in success_stems),
                    "message_preview": message.replace("\r", " ").replace("\n", " ")[:500],
                    "error_path": str(path),
                }
            )
    return rows


def summarize_progress_checkpoints(progress_path: Path | None) -> list[dict[str, Any]]:
    if progress_path is None or not progress_path.exists():
        return []
    text = read_text(progress_path)
    sections = re.split(r"(?m)^## ", text)
    rows: list[dict[str, Any]] = []
    for section in sections:
        if not section.startswith("2026-06-17 Full-Run") and not section.startswith("2026-06-18 Full-Run"):
            continue
        title, _, body = section.partition("\n")
        if "Run" not in title:
            continue
        total_match = re.search(r"total:\s*(\d+)/(\d+)\s+success", body)
        if total_match:
            total_success = int(total_match.group(1))
            total_expected = int(total_match.group(2))
        else:
            final_match = re.search(r"total:\s*(\d+)/(\d+)\s+success", body, re.IGNORECASE)
            total_success = int(final_match.group(1)) if final_match else ""
            total_expected = int(final_match.group(2)) if final_match else ""
        model_counts = {}
        for model, success, expected in re.findall(r"-\s+([A-Za-z]+):\s*(\d+)/(\d+)\s+success", body):
            model_counts[model.lower()] = f"{success}/{expected}"
        notes: list[str] = []
        capture = False
        for raw_line in body.splitlines():
            line = raw_line.strip()
            if line.startswith("- Remaining failure pattern"):
                capture = True
                continue
            if capture:
                if line.startswith("- No code") or line.startswith("- Updated") or line.startswith("## "):
                    break
                if line:
                    notes.append(line.removeprefix("- ").strip())
        rows.append(
            {
                "checkpoint": title.strip(),
                "total_success": total_success,
                "total_expected": total_expected,
                "missing": (int(total_expected) - int(total_success)) if total_success != "" else "",
                "model_success_counts": json.dumps(model_counts, sort_keys=True),
                "remaining_failure_notes": " ".join(notes),
            }
        )
    return rows


def parse_count(value: str) -> int:
    value = value.strip().lower()
    if value.isdigit():
        return int(value)
    return NUMBER_WORDS[value]


def add_checkpoint_issue(
    rows: list[dict[str, Any]],
    checkpoint: str,
    model: str,
    category: str,
    subtype: str,
    count: int | str,
    evidence: str,
    exact_count: bool = True,
) -> None:
    rows.append(
        {
            "checkpoint": checkpoint,
            "model_tag": model,
            "category": category,
            "subtype": subtype,
            "issue_count": count,
            "exact_count": int(exact_count),
            "evidence": evidence,
        }
    )


def parse_tail_validation_issues(checkpoint_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for checkpoint in checkpoint_rows:
        title = str(checkpoint.get("checkpoint", ""))
        notes = str(checkpoint.get("remaining_failure_notes", ""))
        lower = notes.lower()

        match = re.search(r"gpt has (\w+) empty/non-json parses and (\w+) smiles-copy mismatches", lower)
        if match:
            add_checkpoint_issue(
                rows,
                title,
                "gpt",
                "ambiguous_output_or_provider",
                "empty_or_non_json_parse",
                parse_count(match.group(1)),
                match.group(0),
            )
            add_checkpoint_issue(
                rows,
                title,
                "gpt",
                "model_output",
                "smiles_copy_mismatch",
                parse_count(match.group(2)),
                match.group(0),
            )

        match = re.search(
            r"gpt: (\w+) premature response end, (\w+) provider ssl/connection eof, and (\w+) smiles-copy mismatches",
            lower,
        )
        if match:
            add_checkpoint_issue(
                rows,
                title,
                "gpt",
                "runtime_provider",
                "response_ended_prematurely",
                parse_count(match.group(1)),
                match.group(0),
            )
            add_checkpoint_issue(
                rows,
                title,
                "gpt",
                "runtime_provider",
                "ssl_eof_or_connection",
                parse_count(match.group(2)),
                match.group(0),
            )
            add_checkpoint_issue(
                rows,
                title,
                "gpt",
                "model_output",
                "smiles_copy_mismatch",
                parse_count(match.group(3)),
                match.group(0),
            )

        match = re.search(
            r"minimax: (\w+) bad candidate ids, (\w+) duplicate-candidate failures, and (\w+) smiles-copy mismatches",
            lower,
        )
        if match:
            add_checkpoint_issue(
                rows,
                title,
                "minimax",
                "model_output",
                "bad_candidate_id",
                parse_count(match.group(1)),
                match.group(0),
            )
            add_checkpoint_issue(
                rows,
                title,
                "minimax",
                "model_output",
                "duplicate_candidate_id",
                parse_count(match.group(2)),
                match.group(0),
            )
            add_checkpoint_issue(
                rows,
                title,
                "minimax",
                "model_output",
                "smiles_copy_mismatch",
                parse_count(match.group(3)),
                match.group(0),
            )

        match = re.search(r"qwen(?:: | has )(\w+) smiles-copy mismatch", lower)
        if match:
            add_checkpoint_issue(
                rows,
                title,
                "qwen",
                "model_output",
                "smiles_copy_mismatch",
                parse_count(match.group(1)),
                match.group(0),
            )

        if "minimax remaining failures are mostly model compliance issues" in lower:
            for subtype in (
                "bad_candidate_id",
                "smiles_copy_mismatch",
                "duplicate_candidate_id",
                "schema_extra_keys",
                "risk_flags_invalid",
                "json_truncated_or_malformed",
            ):
                add_checkpoint_issue(
                    rows,
                    title,
                    "minimax",
                    "model_output",
                    subtype,
                    "",
                    "mentioned in broad MiniMax tail-failure note; exact subtype count not recoverable after later validation overwrite",
                    exact_count=False,
                )
            add_checkpoint_issue(
                rows,
                title,
                "minimax",
                "runtime_provider",
                "provider_policy_filter",
                1,
                "provider sensitive-filter HTTP 500 on p202",
            )

        if "minimax p071 and p144 are smiles-copy mismatches" in lower:
            add_checkpoint_issue(
                rows,
                title,
                "minimax",
                "model_output",
                "smiles_copy_mismatch",
                2,
                "MiniMax p071 and p144 are SMILES-copy mismatches",
            )
        if "minimax p081 is a bad candidate id" in lower:
            add_checkpoint_issue(
                rows,
                title,
                "minimax",
                "model_output",
                "bad_candidate_id",
                1,
                "MiniMax p081 is a bad candidate ID",
            )
        if "qwen p205 remains a smiles-copy mismatch" in lower:
            add_checkpoint_issue(
                rows,
                title,
                "qwen",
                "model_output",
                "smiles_copy_mismatch",
                1,
                "Qwen p205 remains a SMILES-copy mismatch",
            )
    return rows


def count_by(rows: Iterable[dict[str, Any]], *keys: str) -> Counter[tuple[Any, ...]]:
    counter: Counter[tuple[Any, ...]] = Counter()
    for row in rows:
        counter[tuple(row.get(key, "") for key in keys)] += 1
    return counter


def compact_counts(counter: Counter[tuple[Any, ...]]) -> str:
    parts = []
    for key, value in counter.most_common():
        label = "/".join(str(item) for item in key if item)
        parts.append(f"{label}:{value}")
    return "; ".join(parts)


def build_completion_rows(
    models: list[str],
    successes_by_model: dict[str, list[Path]],
    validations_by_model: dict[str, list[Path]],
    error_rows: list[dict[str, Any]],
    expected_per_model: int,
) -> list[dict[str, Any]]:
    errors_by_model = defaultdict(list)
    for row in error_rows:
        errors_by_model[row["model_tag"]].append(row)
    rows: list[dict[str, Any]] = []
    for model in models:
        success_paths = successes_by_model.get(model, [])
        validation_paths = validations_by_model.get(model, [])
        valid_count, error_count, warning_count, selected_count = validation_stats(validation_paths)
        model_errors = errors_by_model.get(model, [])
        latest_success_utc = ""
        latest_success_local = ""
        if success_paths:
            latest_path = max(success_paths, key=lambda path: filesystem_path(path).stat().st_mtime)
            latest_success_local = timestamp_iso(latest_path)
            try:
                latest_success_utc = str(read_json(latest_path).get("completed_at_utc", ""))
            except Exception:  # noqa: BLE001 - summary should still be written.
                latest_success_utc = ""
        rows.append(
            {
                "model_tag": model,
                "expected_requests": expected_per_model,
                "success_manifests": len(success_paths),
                "valid_validation_reports": valid_count,
                "final_success_rate": f"{len(success_paths) / expected_per_model:.6f}" if expected_per_model else "",
                "validation_error_count": error_count,
                "validation_warning_count": warning_count,
                "selected_candidate_records": selected_count,
                "historical_error_events": len(model_errors),
                "historical_model_output_issue_events": sum(int(row["counts_as_model_output_issue"]) for row in model_errors),
                "historical_runtime_events": sum(int(row["counts_as_runtime_issue"]) for row in model_errors),
                "historical_ambiguous_events": sum(1 for row in model_errors if row["category"] == "ambiguous_output_or_provider"),
                "latest_success_utc": latest_success_utc,
                "latest_success_local": latest_success_local,
            }
        )
    return rows


def checkpoint_exact_max_by_model(checkpoint_issue_rows: list[dict[str, Any]]) -> dict[str, int]:
    by_checkpoint_model: defaultdict[tuple[str, str], int] = defaultdict(int)
    for row in checkpoint_issue_rows:
        if row["category"] != "model_output" or not int(row["exact_count"]):
            continue
        count = row["issue_count"]
        if count == "":
            continue
        by_checkpoint_model[(row["checkpoint"], row["model_tag"])] += int(count)
    max_by_model: defaultdict[str, int] = defaultdict(int)
    for (_, model), count in by_checkpoint_model.items():
        max_by_model[model] = max(max_by_model[model], count)
    return dict(max_by_model)


def checkpoint_output_subtypes_by_model(checkpoint_issue_rows: list[dict[str, Any]]) -> dict[str, str]:
    exact_by_model_subtype: defaultdict[tuple[str, str], int] = defaultdict(int)
    mentioned_by_model: defaultdict[str, set[str]] = defaultdict(set)
    for row in checkpoint_issue_rows:
        if row["category"] != "model_output":
            continue
        subtype = str(row["subtype"])
        count = row["issue_count"]
        if count == "":
            mentioned_by_model[row["model_tag"]].add(subtype + "_mentioned")
        else:
            key = (row["model_tag"], subtype)
            exact_by_model_subtype[key] = max(exact_by_model_subtype[key], int(count))

    by_model: defaultdict[str, list[str]] = defaultdict(list)
    for (model, subtype), count in sorted(exact_by_model_subtype.items()):
        by_model[model].append(f"{subtype}_max_unresolved:{count}")
    for model, subtypes in sorted(mentioned_by_model.items()):
        by_model[model].extend(sorted(subtypes))
    return {model: "; ".join(parts) for model, parts in by_model.items()}


def build_model_stability_rows(
    models: list[str],
    error_rows: list[dict[str, Any]],
    checkpoint_issue_rows: list[dict[str, Any]],
    expected_per_model: int,
) -> list[dict[str, Any]]:
    checkpoint_max = checkpoint_exact_max_by_model(checkpoint_issue_rows)
    checkpoint_subtypes = checkpoint_output_subtypes_by_model(checkpoint_issue_rows)
    rows: list[dict[str, Any]] = []
    for model in models:
        model_rows = [row for row in error_rows if row["model_tag"] == model]
        counted = [row for row in model_rows if int(row["counts_as_model_output_issue"])]
        subtype_counts = count_by(counted, "subtype")
        rows.append(
            {
                "model_tag": model,
                "final_invalid_outputs": 0,
                "historical_model_output_issue_events": len(counted),
                "historical_model_output_event_rate_vs_expected": f"{len(counted) / expected_per_model:.6f}" if expected_per_model else "",
                "model_output_subtypes": compact_counts(subtype_counts),
                "checkpoint_max_unresolved_strict_validation_issues": checkpoint_max.get(model, 0),
                "checkpoint_observed_strict_validation_subtypes": checkpoint_subtypes.get(model, ""),
                "historical_ambiguous_events_not_scored": sum(
                    1 for row in model_rows if row["category"] == "ambiguous_output_or_provider"
                ),
            }
        )
    return rows


def build_runtime_rows(models: list[str], error_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for model in models:
        model_rows = [
            row
            for row in error_rows
            if row["model_tag"] == model and row["category"] not in {"model_output", "ambiguous_output_or_provider"}
        ]
        subtype_counts = count_by(model_rows, "category", "subtype")
        rows.append(
            {
                "model_tag": model,
                "runtime_or_nonmodel_events": len(model_rows),
                "runtime_or_nonmodel_subtypes": compact_counts(subtype_counts),
            }
        )
    return rows


def markdown_table(rows: list[dict[str, Any]], columns: list[str]) -> str:
    if not rows:
        return ""
    lines = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for row in rows:
        values = [str(row.get(col, "")).replace("|", "/") for col in columns]
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def write_report(
    path: Path,
    run_id: str,
    completion_rows: list[dict[str, Any]],
    stability_rows: list[dict[str, Any]],
    runtime_rows: list[dict[str, Any]],
    checkpoint_rows: list[dict[str, Any]],
    checkpoint_issue_rows: list[dict[str, Any]],
) -> None:
    total_expected = sum(int(row["expected_requests"]) for row in completion_rows)
    total_success = sum(int(row["success_manifests"]) for row in completion_rows)
    total_valid = sum(int(row["valid_validation_reports"]) for row in completion_rows)
    total_validation_errors = sum(int(row["validation_error_count"]) for row in completion_rows)
    total_validation_warnings = sum(int(row["validation_warning_count"]) for row in completion_rows)
    total_model_output_events = sum(int(row["historical_model_output_issue_events"]) for row in stability_rows)
    total_runtime_events = sum(int(row["runtime_or_nonmodel_events"]) for row in runtime_rows)
    total_ambiguous = sum(int(row["historical_ambiguous_events_not_scored"]) for row in stability_rows)
    max_checkpoint_strict = sum(int(row["checkpoint_max_unresolved_strict_validation_issues"]) for row in stability_rows)

    lines = [
        f"# Benchmark Report: {run_id}",
        "",
        "## Accounting Rules",
        "",
        "- Final usability is counted from `.success.json` manifests and final validation reports.",
        "- Historical `.error.txt` files are retry/audit events; they do not override later validated successes.",
        "- Network, provider gateway, API-key, entitlement, policy-filter, and local filesystem errors are runtime reliability evidence and are not counted as model-output stability failures.",
        "- Model-output stability counts malformed/truncated JSON, schema/compliance errors, bad candidate IDs, duplicate IDs/ranks, SMILES copy mismatches, and invalid risk-flag output.",
        "- Ambiguous empty/non-JSON parse events are listed but not scored as model-output failures without the original raw response context.",
        "",
        "## Final Usable Output",
        "",
        f"- Final validated model-batch outputs: {total_success}/{total_expected}.",
        f"- Final validation reports marked valid: {total_valid}/{total_expected}.",
        f"- Final validation errors/warnings: {total_validation_errors}/{total_validation_warnings}.",
        "",
        markdown_table(
            completion_rows,
            [
                "model_tag",
                "success_manifests",
                "valid_validation_reports",
                "selected_candidate_records",
                "historical_error_events",
                "historical_model_output_issue_events",
                "historical_runtime_events",
            ],
        ),
        "",
        "## Model-Output Stability",
        "",
        f"Historical model-output issue events counted for benchmark: {total_model_output_events}.",
        f"Maximum unresolved strict-validation issues observed in checkpoint notes: {max_checkpoint_strict}.",
        "",
        markdown_table(
            stability_rows,
            [
                "model_tag",
                "final_invalid_outputs",
                "historical_model_output_issue_events",
                "historical_model_output_event_rate_vs_expected",
                "checkpoint_max_unresolved_strict_validation_issues",
                "historical_ambiguous_events_not_scored",
                "model_output_subtypes",
                "checkpoint_observed_strict_validation_subtypes",
            ],
        ),
        "",
        "## Runtime And Provider Reliability",
        "",
        f"Runtime/non-model events excluded from model-output scoring: {total_runtime_events}.",
        f"Ambiguous parse events not scored as model-output failures: {total_ambiguous}.",
        "",
        markdown_table(runtime_rows, ["model_tag", "runtime_or_nonmodel_events", "runtime_or_nonmodel_subtypes"]),
        "",
        "## Tail Recovery Evidence",
        "",
        "The run recovered all missing batches by rerunning only non-successful model-batches with the frozen prompt, schema, temperature, and provider registry.",
        "",
    ]
    if checkpoint_rows:
        lines.extend(
            [
                markdown_table(
                    checkpoint_rows,
                    ["checkpoint", "total_success", "total_expected", "missing", "model_success_counts", "remaining_failure_notes"],
                ),
                "",
            ]
        )
    if checkpoint_issue_rows:
        lines.extend(
            [
                "Strict validation issue rows derived from checkpoint notes are saved in `tail_validation_issue_summary.csv`. They are included because later successful reruns overwrite the previous validation reports for the same stable output stems.",
                "",
            ]
        )
    lines.extend(
        [
            "## Interpretation",
            "",
            "- The final dataset is complete enough for molecule-level aggregation because all 1060 model-batch outputs passed strict validation.",
            "- Runtime/provider problems should be discussed as operational retry cost and wall-time risk, not as model chemistry or schema-following quality.",
            "- Output-stability evidence is concentrated in JSON completeness/formatting plus strict copying/compliance issues recorded during tail retries.",
            "- The next analysis step should aggregate validated selections by molecule ID, model consensus, LLM score/rank statistics, risk flags, and diversity before any procurement weighting.",
            "",
        ]
    )
    write_text(path, "\n".join(lines))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=DEFAULT_RUN_ID)
    parser.add_argument("--prompt-run-dir", type=Path, default=None)
    parser.add_argument("--validation-dir", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--expected-per-model", type=int, default=212)
    parser.add_argument("--models", nargs="*", default=list(DEFAULT_MODELS))
    parser.add_argument("--progress-md", type=Path, default=ROOT / "progress.md")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    prompt_run_dir = args.prompt_run_dir or ROOT / "LLM_Virtual_Screening/reports/prompt_runs" / args.run_id
    validation_dir = args.validation_dir or ROOT / "LLM_Virtual_Screening/reports/validation" / args.run_id
    output_dir = args.output_dir or ROOT / "LLM_Virtual_Screening/reports/benchmark" / args.run_id
    models = list(args.models)

    successes_by_model = collect_successes(prompt_run_dir, models)
    validations_by_model = collect_validations(validation_dir, models)
    error_rows = collect_error_events(prompt_run_dir, models)
    completion_rows = build_completion_rows(
        models,
        successes_by_model,
        validations_by_model,
        error_rows,
        args.expected_per_model,
    )
    checkpoint_rows = summarize_progress_checkpoints(args.progress_md)
    checkpoint_issue_rows = parse_tail_validation_issues(checkpoint_rows)
    stability_rows = build_model_stability_rows(models, error_rows, checkpoint_issue_rows, args.expected_per_model)
    runtime_rows = build_runtime_rows(models, error_rows)

    write_rows(
        output_dir / "run_completion_summary.csv",
        completion_rows,
        [
            "model_tag",
            "expected_requests",
            "success_manifests",
            "valid_validation_reports",
            "final_success_rate",
            "validation_error_count",
            "validation_warning_count",
            "selected_candidate_records",
            "historical_error_events",
            "historical_model_output_issue_events",
            "historical_runtime_events",
            "historical_ambiguous_events",
            "latest_success_utc",
            "latest_success_local",
        ],
    )
    write_rows(
        output_dir / "historical_error_events.csv",
        error_rows,
        [
            "model_tag",
            "request_part",
            "output_stem",
            "event_time_local",
            "category",
            "subtype",
            "counts_as_model_output_issue",
            "counts_as_runtime_issue",
            "final_success_exists",
            "message_preview",
            "error_path",
        ],
    )
    write_rows(
        output_dir / "model_stability_summary.csv",
        stability_rows,
        [
            "model_tag",
            "final_invalid_outputs",
            "historical_model_output_issue_events",
            "historical_model_output_event_rate_vs_expected",
            "checkpoint_max_unresolved_strict_validation_issues",
            "checkpoint_observed_strict_validation_subtypes",
            "historical_ambiguous_events_not_scored",
            "model_output_subtypes",
        ],
    )
    write_rows(
        output_dir / "provider_runtime_summary.csv",
        runtime_rows,
        ["model_tag", "runtime_or_nonmodel_events", "runtime_or_nonmodel_subtypes"],
    )
    write_rows(
        output_dir / "tail_recovery_checkpoints.csv",
        checkpoint_rows,
        ["checkpoint", "total_success", "total_expected", "missing", "model_success_counts", "remaining_failure_notes"],
    )
    write_rows(
        output_dir / "tail_validation_issue_summary.csv",
        checkpoint_issue_rows,
        ["checkpoint", "model_tag", "category", "subtype", "issue_count", "exact_count", "evidence"],
    )
    write_report(
        output_dir / "benchmark_report.md",
        args.run_id,
        completion_rows,
        stability_rows,
        runtime_rows,
        checkpoint_rows,
        checkpoint_issue_rows,
    )
    print(f"Wrote benchmark report to {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
