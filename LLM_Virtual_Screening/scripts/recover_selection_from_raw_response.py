"""Recover and validate complete model JSON embedded after response prose; never call an API."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from LLM_Virtual_Screening.scripts.run_prompt_sweep import extract_content_json, portable_path, write_json_safely, write_success_manifest
from LLM_Virtual_Screening.scripts.validate_llm_selection import TARGET_ID, load_candidate_cards, validate_selection


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request-dir", type=Path, required=True)
    parser.add_argument("--report-dir", type=Path, required=True)
    parser.add_argument("--validation-dir", type=Path, required=True)
    parser.add_argument("--model-tag", required=True)
    parser.add_argument("--min-candidates", type=int, default=12)
    parser.add_argument("--max-candidates", type=int, default=20)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    counts = {"error_files": 0, "recovered_valid": 0, "recovered_invalid": 0, "unparsed": 0, "skipped_success": 0}
    args.validation_dir.mkdir(parents=True, exist_ok=True)
    for error_path in sorted(args.report_dir.glob("*.error.txt")):
        match = re.match(r"(p\d{3})_.*_rep1\.error\.txt$", error_path.name)
        if not match:
            continue
        counts["error_files"] += 1
        part = match.group(1)
        stem = error_path.name.removesuffix(".error.txt")
        request_path = args.request_dir / f"{part}_{args.model_tag}.request.json"
        raw_path = args.report_dir / f"{stem}.raw_response.json"
        selection_path = args.report_dir / f"{stem}.selection.json"
        validation_path = args.validation_dir / f"{stem}.selection.validation.json"
        success_path = args.report_dir / f"{stem}.success.json"
        receipt_path = args.report_dir / f"{stem}.raw_reparse_receipt.json"
        if success_path.exists():
            counts["skipped_success"] += 1
            continue
        if not request_path.exists() or not raw_path.exists():
            counts["unparsed"] += 1
            continue
        response = json.loads(raw_path.read_text(encoding="utf-8-sig"))
        try:
            selection = extract_content_json(response)
        except json.JSONDecodeError:
            selection = None
        if selection is None:
            counts["unparsed"] += 1
            continue
        request = json.loads(request_path.read_text(encoding="utf-8-sig"))
        batch_path = Path(request["metadata"]["candidate_batch_jsonl"])
        report = validate_selection(
            selection,
            load_candidate_cards(batch_path),
            args.min_candidates,
            args.max_candidates,
            TARGET_ID,
        )
        write_json_safely(selection_path, selection)
        write_json_safely(validation_path, report)
        if not report["valid"]:
            counts["recovered_invalid"] += 1
            continue
        receipt = {
            "recovery_type": "complete_json_embedded_after_response_prose",
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "request": portable_path(request_path),
            "raw_response": portable_path(raw_path),
            "selection": portable_path(selection_path),
            "validation": portable_path(validation_path),
            "scientific_content_changed": False,
            "sha256": {
                "request": sha256(request_path),
                "raw_response": sha256(raw_path),
                "selection": sha256(selection_path),
                "validation": sha256(validation_path),
            },
        }
        write_json_safely(receipt_path, receipt)
        write_success_manifest(
            success_path,
            request_path,
            1,
            args.model_tag,
            selection_path,
            raw_path,
            args.validation_dir,
            "passed",
        )
        success = json.loads(success_path.read_text(encoding="utf-8"))
        success["raw_response_recovery"] = {
            "type": receipt["recovery_type"],
            "receipt_path": portable_path(receipt_path),
            "receipt_sha256": sha256(receipt_path),
        }
        write_json_safely(success_path, success)
        counts["recovered_valid"] += 1
    print(json.dumps(counts, ensure_ascii=False))


if __name__ == "__main__":
    main()
