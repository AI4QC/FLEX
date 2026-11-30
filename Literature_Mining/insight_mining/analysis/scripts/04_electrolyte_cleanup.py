"""
Clean and summarize electrolyte insight results.

This script keeps the raw export untouched and generates:
1. A deduplicated JSONL with one record per doc_id
2. A machine-readable cleaned summary JSON

Run from project root:
    python analysis/scripts/04_electrolyte_cleanup.py
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List


RAW_PATH = Path("results/electrolyte/raw/electrolyte_insight_records_raw.jsonl")
CLEANED_JSONL_PATH = Path("results/electrolyte/processed/electrolyte_insight_records_cleaned.jsonl")
SUMMARY_PATH = Path("results/electrolyte/processed/electrolyte_summary.json")
LEGACY_READ_TIMEOUT = re.compile(
    r"HTTPS?ConnectionPool\([^)]*\): Read timed out\. \(read timeout=(\d+(?:\.\d+)?)\)"
)


def load_jsonl(path: Path) -> List[Dict]:
    records: List[Dict] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
    return records


def is_error_record(record: Dict) -> bool:
    reason = str(record.get("reason", ""))
    return bool(record.get("error")) or reason.startswith("llm_error")


def choose_record(records: List[Dict]) -> Dict:
    non_error = [record for record in records if not is_error_record(record)]
    if non_error:
        return non_error[-1]
    return records[-1]


def deduplicate(records: Iterable[Dict]) -> List[Dict]:
    by_doc_id: Dict[str, List[Dict]] = defaultdict(list)
    for record in records:
        doc_id = str(record.get("doc_id", "")).strip()
        if not doc_id:
            continue
        by_doc_id[doc_id].append(record)

    cleaned = [choose_record(items) for _, items in sorted(by_doc_id.items())]
    return cleaned


def counter_from_values(values: Iterable[str]) -> Dict[str, int]:
    counter = Counter()
    for value in values:
        key = str(value).strip()
        if key:
            counter[key] += 1
    return dict(counter.most_common())


def build_summary(raw_records: List[Dict], cleaned_records: List[Dict]) -> Dict:
    relevant_records = [r for r in cleaned_records if r.get("is_electrolyte_relevant") is True]
    error_records = [r for r in cleaned_records if is_error_record(r)]

    electrolyte_type = Counter()
    application = Counter()
    performance_targets = Counter()
    computational_descriptors = Counter()

    for record in relevant_records:
        electrolyte_type[str(record.get("electrolyte_type", "")).strip() or "unknown"] += 1
        application[str(record.get("application", "")).strip() or "unknown"] += 1

        for item in record.get("performance_targets", []):
            if isinstance(item, dict):
                prop = str(item.get("property", "")).strip()
                if prop:
                    performance_targets[prop] += 1

        for item in record.get("computational_descriptors", []):
            desc = str(item).strip()
            if desc:
                computational_descriptors[desc] += 1

    return {
        "source_file": str(RAW_PATH).replace("\\", "/"),
        "cleaned_file": str(CLEANED_JSONL_PATH).replace("\\", "/"),
        "dedup_rule": (
            "group by doc_id; keep the last non-error record; "
            "if all rows are errors, keep the last row"
        ),
        "raw_records": len(raw_records),
        "unique_doc_ids": len({str(r.get('doc_id', '')).strip() for r in raw_records if str(r.get('doc_id', '')).strip()}),
        "cleaned_records": len(cleaned_records),
        "cleaned_successful": len(cleaned_records) - len(error_records),
        "cleaned_errors": len(error_records),
        "cleaned_electrolyte_relevant": len(relevant_records),
        "electrolyte_type_counts": dict(electrolyte_type.most_common()),
        "application_counts": dict(application.most_common()),
        "performance_target_counts": dict(performance_targets.most_common()),
        "computational_descriptor_counts": dict(computational_descriptors.most_common()),
    }


def write_jsonl(path: Path, records: Iterable[Dict]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for record in records:
            # Drop the connection details from archived requests diagnostics.
            error = str(record.get("error", ""))
            if match := LEGACY_READ_TIMEOUT.fullmatch(error):
                message = f"LLM read timed out after {match[1]} seconds."
                record = {**record, "error": message}
                if record.get("reason") == f"llm_error: {error}":
                    record["reason"] = f"llm_error: {message}"
            # Preserve the source comma in decoded evidence.
            line = json.dumps(record, ensure_ascii=False).replace("\uff0c", r"\uff0c")
            f.write(line + "\n")


def main() -> None:
    raw_records = load_jsonl(RAW_PATH)
    cleaned_records = deduplicate(raw_records)
    summary = build_summary(raw_records, cleaned_records)

    write_jsonl(CLEANED_JSONL_PATH, cleaned_records)
    SUMMARY_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Raw records: {summary['raw_records']}")
    print(f"Unique doc_ids: {summary['unique_doc_ids']}")
    print(f"Cleaned records: {summary['cleaned_records']}")
    print(f"Cleaned relevant: {summary['cleaned_electrolyte_relevant']}")
    print(f"Cleaned errors: {summary['cleaned_errors']}")
    print(f"[OK] Wrote {CLEANED_JSONL_PATH}")
    print(f"[OK] Wrote {SUMMARY_PATH}")


if __name__ == "__main__":
    main()
