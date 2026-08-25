from __future__ import annotations

import csv
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

from .io_utils import contains_prefilter_keyword, discover_files, read_text_from_file
from .llm_client import LLMConfig, chat_completion, parse_json_from_text
from .prompting import SYSTEM_PROMPT, build_user_prompt, empty_result

logger = logging.getLogger(__name__)


def load_processed_files(output_dir: Path) -> set:
    """Load successfully processed files for resume mode."""
    jsonl_path = output_dir / "ml_scan_records.jsonl"
    if not jsonl_path.exists():
        return set()

    processed = set()
    with jsonl_path.open("r", encoding="utf-8") as f:
        for line in f:
            try:
                rec = json.loads(line)
                # Only keep successful records and skip previous errors.
                if "source_path" in rec and not rec.get("reason", "").startswith("llm_error"):
                    processed.add(Path(rec["source_path"]).stem)
            except:
                continue
    return processed



def _progress_bar(current: int, total: int, width: int = 40, extra: str = "") -> str:
    """Build a plain text progress bar."""
    pct = current / total if total else 0
    filled = int(width * pct)
    bar = "#" * filled + "-" * (width - filled)
    return f"\r[{bar}] {current}/{total} ({pct:.1%}) {extra}"


@dataclass
class ScanConfig:
    input_dir: Path
    output_dir: Path
    file_patterns: List[str]
    recursive: bool
    max_chars_for_llm: int
    min_text_chars: int
    prefilter_keywords: List[str]
    llm: LLMConfig
    max_workers: int = 5


@dataclass
class FileTask:
    """File task to process."""
    path: Path
    doc_id: str
    text: str
    meta: Dict


def phase1_extract_and_filter(cfg: ScanConfig, files: List[Path], log_file: Path, processed: set) -> Tuple[List[FileTask], Dict]:
    """Phase 1: extract text and apply keyword filtering."""
    print("\nPhase 1: Text extraction and keyword filter")
    if processed:
        print(f"   Skipping already processed files: {len(processed)}")
    print("=" * 60)

    tasks: List[FileTask] = []
    stats = {
        "scanned": 0,
        "skipped_invalid": 0,
        "skipped_short": 0,
        "prefilter_hit": 0,
    }

    start_time = time.time()
    total = len(files)

    with log_file.open("w", encoding="utf-8") as f_log:
        f_log.write(f"Phase 1 started: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f_log.write("-" * 60 + "\n")

        for idx, path in enumerate(files):
            stats["scanned"] += 1
            elapsed = time.time() - start_time
            doc_id = path.stem

            # Skip already processed files.
            if doc_id in processed:
                continue

            # Progress bar.
            if total > 0:
                speed = stats["scanned"] / elapsed if elapsed > 0 else 0
                eta = (total - stats["scanned"]) / speed if speed > 0 else 0
                eta_str = f"ETA: {int(eta // 60)}m{int(eta % 60)}s"
                print(_progress_bar(stats["scanned"], total, extra=eta_str), end="", flush=True)

            # Extract text.
            text, meta = read_text_from_file(path)
            doc_id = path.stem

            if len(text) == 0:
                stats["skipped_invalid"] += 1
                f_log.write(f"[SKIP-INVALID] {path.name}\n")
            elif len(text) < cfg.min_text_chars:
                stats["skipped_short"] += 1
                f_log.write(f"[SKIP-SHORT] {path.name} ({len(text)} chars)\n")
            else:
                # Keyword filter.
                hit = contains_prefilter_keyword(text, cfg.prefilter_keywords)
                if hit:
                    stats["prefilter_hit"] += 1
                    tasks.append(FileTask(path=path, doc_id=doc_id, text=text, meta=meta))
                    f_log.write(f"[PREFILTER-HIT] {path.name} ({len(text)} chars)\n")
                else:
                    f_log.write(f"[PREFILTER-MISS] {path.name}\n")

        elapsed = time.time() - start_time
        f_log.write("-" * 60 + "\n")
        f_log.write(f"Phase 1 completed: {elapsed:.1f} seconds\n")
        f_log.write(f"Keyword hits: {stats['prefilter_hit']} files\n")

    print()
    print(f"Phase 1 done: {int(elapsed // 60)}m{int(elapsed % 60)}s")
    print(f"   Keyword hits: {stats['prefilter_hit']} files")
    print()

    return tasks, stats


def _call_llm_for_task(task: FileTask, cfg: ScanConfig) -> Dict:
    """Call the LLM for one task."""
    try:
        prompt = build_user_prompt(doc_id=task.doc_id, text=task.text[:cfg.max_chars_for_llm])
        raw = chat_completion(cfg.llm, SYSTEM_PROMPT, prompt)
        parsed = parse_json_from_text(raw)
        return {
            **parsed,
            "source_path": str(task.path),
            "prefilter_hit": True,
            "meta": task.meta,
            "error": None,
        }
    except Exception as exc:
        return {
            **empty_result(task.doc_id, f"llm_error: {exc}"),
            "source_path": str(task.path),
            "prefilter_hit": True,
            "meta": task.meta,
            "error": str(exc),
        }


def phase2_llm_concurrent(cfg: ScanConfig, tasks: List[FileTask], log_file: Path) -> Tuple[List[Dict], Dict]:
    """Phase 2: call the LLM concurrently."""
    print(f"\nPhase 2: Concurrent LLM calls (workers: {cfg.max_workers})")
    print("=" * 60)

    results: List[Dict] = []
    stats = {"ml_relevant": 0, "errors": 0, "completed": 0}
    start_time = time.time()
    total = len(tasks)

    with log_file.open("a", encoding="utf-8") as f_log:
        f_log.write(f"\nPhase 2 started: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f_log.write(f"Workers: {cfg.max_workers}\n")
        f_log.write("-" * 60 + "\n")

        with ThreadPoolExecutor(max_workers=cfg.max_workers) as executor:
            future_to_task = {executor.submit(_call_llm_for_task, task, cfg): task for task in tasks}

            for future in as_completed(future_to_task):
                task = future_to_task[future]
                result = future.result()
                results.append(result)
                stats["completed"] += 1

                if result.get("error"):
                    stats["errors"] += 1
                    f_log.write(f"[LLM-ERROR] {task.path.name}: {result['error']}\n")
                else:
                    if result.get("is_ml_relevant"):
                        stats["ml_relevant"] += 1
                    f_log.write(f"[LLM-OK] {task.path.name} -> {result.get('is_ml_relevant')}\n")
                f_log.flush()

                elapsed = time.time() - start_time
                speed = stats["completed"] / elapsed if elapsed > 0 else 0
                eta = (total - stats["completed"]) / speed if speed > 0 else 0
                eta_str = f"ETA: {int(eta // 60)}m{int(eta % 60)}s"
                extra = f"ML: {stats['ml_relevant']} | {eta_str}"
                print(_progress_bar(stats["completed"], total, extra=extra), end="", flush=True)

        elapsed = time.time() - start_time
        f_log.write("-" * 60 + "\n")
        f_log.write(f"Phase 2 completed: {elapsed:.1f} seconds, ML-relevant: {stats['ml_relevant']}\n")

    print()
    print(f"Phase 2 done: {int(elapsed // 60)}m{int(elapsed % 60)}s")
    return results, stats


def run_scan(cfg: ScanConfig, dry_run: bool = False, resume: bool = True) -> Dict:
    """Run the main scan."""
    cfg.output_dir.mkdir(parents=True, exist_ok=True)

    # Load processed files for resume mode.
    processed = set()
    if resume:
        processed = load_processed_files(cfg.output_dir)
        if processed:
            print(f"Resume mode: found {len(processed)} already processed files\n")

    print("Scanning files...")
    files = discover_files(cfg.input_dir, cfg.file_patterns, cfg.recursive)
    total = len(files)
    print(f"Found {total} files")
    if processed:
        print(f"   Skipping already processed files: {len(processed)}")
        print(f"   Remaining files: {total - len(processed)}")
    print()

    # Count file types.
    ext_count: Dict[str, int] = {}
    for f in files:
        ext_count[f.suffix.lower()] = ext_count.get(f.suffix.lower(), 0) + 1
    for ext, cnt in sorted(ext_count.items()):
        print(f"   {ext}: {cnt}")

    log_file = cfg.output_dir / "scan_log.txt"
    start_time = time.time()

    # Phase 1: extract text and apply keyword filtering.
    tasks, phase1_stats = phase1_extract_and_filter(cfg, files, log_file, processed)

    # Phase 2: call the LLM.
    if dry_run:
        print("\nDry-run mode: skipping LLM calls")
        results = []
        phase2_stats = {"ml_relevant": 0, "errors": 0}
    else:
        results, phase2_stats = phase2_llm_concurrent(cfg, tasks, log_file)

    # Write output in append mode when resuming.
    out_jsonl = cfg.output_dir / "ml_scan_records.jsonl"
    rows = []
    if processed:
        # Read existing results.
        with out_jsonl.open("r", encoding="utf-8") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                    # Keep successful records and skip previous error records.
                    if rec.get("reason", "").startswith("llm_error"):
                        continue
                    rows.append(flatten_record(rec))
                except:
                    continue
        # Append new results.
        with out_jsonl.open("a", encoding="utf-8") as f:
            for rec in results:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                rows.append(flatten_record(rec))
    else:
        with out_jsonl.open("w", encoding="utf-8") as f:
            for rec in results:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                rows.append(flatten_record(rec))

    write_csv(cfg.output_dir / "ml_scan_records.csv", rows)

    # Write ML-relevant papers separately.
    ml_rows = [r for r in rows if r.get("is_ml_relevant") is True]
    write_csv(cfg.output_dir / "ml_relevant_papers.csv", ml_rows)
    print(f"   ML-relevant papers saved separately: ml_relevant_papers.csv ({len(ml_rows)} rows)")

    # Write complete ML-relevant JSONL separately.
    ml_jsonl = cfg.output_dir / "ml_relevant_papers.jsonl"
    ml_records = [r for r in results if r.get("is_ml_relevant") is True]
    with ml_jsonl.open("w", encoding="utf-8") as f:
        for rec in ml_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # Summary.
    total_time = time.time() - start_time
    summary = {
        "input_dir": str(cfg.input_dir),
        "output_dir": str(cfg.output_dir),
        "total_files": total,
        "scanned": phase1_stats["scanned"],
        "prefilter_hit": phase1_stats["prefilter_hit"],
        "ml_relevant": phase2_stats["ml_relevant"],
        "skipped_short": phase1_stats["skipped_short"],
        "skipped_invalid": phase1_stats["skipped_invalid"],
        "errors": phase2_stats["errors"],
        "dry_run": dry_run,
        "elapsed_sec": round(total_time, 1),
    }

    print("\n" + "=" * 60)
    print(f"All done. Total time: {int(total_time // 60)}m{int(total_time % 60)}s")
    print(f"   ML-relevant: {phase2_stats['ml_relevant']}")
    print("=" * 60)

    (cfg.output_dir / "ml_run_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


def flatten_record(rec: Dict) -> Dict:
    metrics = rec.get("metrics") or {}
    return {
        "doc_id": rec.get("doc_id"),
        "source_path": rec.get("source_path"),
        "is_ml_relevant": rec.get("is_ml_relevant"),
        "relevance_score": rec.get("relevance_score"),
        "confidence": rec.get("confidence"),
        "task_type": rec.get("task_type"),
        "featurization": "; ".join(rec.get("featurization", [])),
        "algorithms": "; ".join(rec.get("algorithms", [])),
        "targets": "; ".join(rec.get("targets", [])),
        "R2": metrics.get("R2"),
        "MAE": metrics.get("MAE"),
        "RMSE": metrics.get("RMSE"),
        "AUC": metrics.get("AUC"),
        "dataset_size": rec.get("dataset_size"),
        "reason": rec.get("reason"),
        "prefilter_hit": rec.get("prefilter_hit"),
    }


def write_csv(path: Path, rows: List[Dict]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = list(rows[0].keys())
    try:
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
    except PermissionError:
        # The CSV may be open in Excel; write a fallback file instead.
        alt = path.with_name(path.stem + "_new.csv")
        with alt.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        print(f"{path.name} is locked; saved fallback output to {alt.name}")
