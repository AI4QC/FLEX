"""
Electrolyte Performance Insight Extraction

Extract electrolyte design insights from ALL papers (not just ML-relevant ones).
Extracts: performance targets, screening criteria, DFT/MD descriptors,
structure-property relationships.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Literature_Mining.insight_mining.src.io_utils import (  # noqa: E402
    contains_prefilter_keyword,
    discover_files,
    read_text_from_file,
)
from Literature_Mining.insight_mining.src.llm_client import (  # noqa: E402
    LLMConfig,
    chat_completion,
    parse_json_from_text,
)
from Literature_Mining.insight_mining.src.prompting import (  # noqa: E402
    SYSTEM_PROMPT_ELECTROLYTE,
    build_user_prompt_electrolyte,
    empty_result_electrolyte,
)

logger = logging.getLogger(__name__)

# Electrolyte-specific keywords (broader than ML keywords)
ELECTROLYTE_KEYWORDS = [
    "electrolyte", "solvent", "additive", "salt",
    "conductivity", "ionic conductivity", "transference",
    "oxidation stability", "reduction stability", "electrochemical window",
    "SEI", "CEI", "solid electrolyte interphase",
    "solvation", "desolvation", "coordination",
    "viscosity", "density", "dielectric",
    "HOMO", "LUMO", "ESP", "dipole",
    "DFT", "molecular dynamics", "ab initio",
    "fluorinated", "fluorine", "fluoro",
    "lithium", "sodium", "battery",
    "high voltage", "safety", "thermal stability",
    "flammability", "flash point",
    "binding energy", "solvation energy",
    "interface", "interphase",
]


def _progress_bar(current: int, total: int, width: int = 40, extra: str = "") -> str:
    pct = current / total if total else 0
    filled = int(width * pct)
    bar = "#" * filled + "-" * (width - filled)
    return f"\r[{bar}] {current}/{total} ({pct:.1%}) {extra}"


def load_config(config_path: Path) -> Dict:
    return json.loads(config_path.read_text(encoding="utf-8-sig"))


def call_llm_electrolyte(task: Dict, llm_cfg: LLMConfig, max_chars: int) -> Dict:
    """Call LLM for electrolyte insight extraction"""
    try:
        prompt = build_user_prompt_electrolyte(
            doc_id=task["doc_id"],
            text=task["text"][:max_chars],
        )
        raw = chat_completion(llm_cfg, SYSTEM_PROMPT_ELECTROLYTE, prompt)
        parsed = parse_json_from_text(raw)
        return {
            **parsed,
            "source_path": task["source_path"],
            "error": None,
        }
    except Exception as exc:
        return {
            **empty_result_electrolyte(task["doc_id"], f"llm_error: {exc}"),
            "source_path": task["source_path"],
            "error": str(exc),
        }


def load_processed(output_dir: Path) -> set:
    """Load already-processed doc_ids for resume (skip errors)"""
    jsonl_path = output_dir / "electrolyte_insight_records_raw.jsonl"
    if not jsonl_path.exists():
        return set()
    processed = set()
    with jsonl_path.open("r", encoding="utf-8") as f:
        for line in f:
            try:
                rec = json.loads(line)
                reason = rec.get("reason", "")
                error = rec.get("error")
                # Only count as processed if NOT an error
                if not reason.startswith("llm_error") and not error:
                    processed.add(rec.get("doc_id"))
            except:
                continue
    return processed


def run_electrolyte_scan(config_path: Path):
    cfg = load_config(config_path)
    input_dir = Path(cfg["input_dir"])
    output_dir = Path(cfg["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)

    llm_cfg = LLMConfig(
        base_url=cfg["llm"]["base_url"],
        model=cfg["llm"]["model"],
        api_key_env=cfg["llm"].get("api_key_env", "SILICONFLOW_API_KEY"),
        temperature=float(cfg["llm"].get("temperature", 0.0)),
        max_tokens=int(cfg["llm"].get("max_tokens", 1200)),
        timeout_sec=int(cfg["llm"].get("timeout_sec", 120)),
        enable_thinking=bool(cfg["llm"].get("enable_thinking", False)),
    )
    max_chars = int(cfg.get("max_chars_for_llm", 22000))
    min_chars = int(cfg.get("min_text_chars", 200))
    max_workers = int(cfg.get("max_workers", 5))

    # Discover files
    print("Scanning files...")
    patterns = cfg.get("file_patterns", ["*.xml", "*.pdf"])
    files = discover_files(input_dir, patterns, recursive=True)
    print(f"Found {len(files)} files\n")

    # Resume
    processed = load_processed(output_dir)
    if processed:
        print(f"Resume mode: skipping {len(processed)} already processed files\n")

    # Phase 1: Extract text + keyword filter
    print("Phase 1: Text extraction and keyword filter")
    print("=" * 60)

    tasks = []
    start = time.time()
    total = len(files)

    for idx, path in enumerate(files):
        doc_id = path.stem
        if doc_id in processed:
            continue

        if (idx + 1) % 100 == 0 or idx == total - 1:
            elapsed = time.time() - start
            speed = (idx + 1) / elapsed if elapsed > 0 else 0
            eta = (total - idx - 1) / speed if speed > 0 else 0
            print(_progress_bar(idx + 1, total, extra=f"ETA: {int(eta//60)}m{int(eta%60)}s"), end="", flush=True)

        text, meta = read_text_from_file(path)
        if len(text) < min_chars:
            continue

        if contains_prefilter_keyword(text, ELECTROLYTE_KEYWORDS):
            tasks.append({
                "doc_id": doc_id,
                "text": text,
                "source_path": str(path),
            })

    elapsed = time.time() - start
    print(f"\nPhase 1 done: {int(elapsed//60)}m{int(elapsed%60)}s")
    print(f"   Keyword hits: {len(tasks)} files\n")

    if not tasks:
        print("No new files to process.")
        return

    # Phase 2: Concurrent LLM calls
    print(f"Phase 2: LLM insight extraction (workers: {max_workers})")
    print("=" * 60)

    out_jsonl = output_dir / "electrolyte_insight_records_raw.jsonl"
    log_file = output_dir / "electrolyte_scan.log"
    completed = 0
    errors = 0
    relevant = 0
    start = time.time()

    with out_jsonl.open("a", encoding="utf-8") as f_out, \
         log_file.open("a", encoding="utf-8") as f_log:

        f_log.write(f"\n{'='*60}\n")
        f_log.write(f"Run started: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f_log.write(f"Tasks: {len(tasks)}, Workers: {max_workers}\n")

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(call_llm_electrolyte, task, llm_cfg, max_chars): task
                for task in tasks
            }

            for future in as_completed(futures):
                task = futures[future]
                result = future.result()
                completed += 1

                f_out.write(json.dumps(result, ensure_ascii=False) + "\n")
                f_out.flush()

                if result.get("error"):
                    errors += 1
                    f_log.write(f"[ERROR] {task['doc_id']}: {result['error']}\n")
                else:
                    is_rel = result.get("is_electrolyte_relevant", False)
                    if is_rel:
                        relevant += 1
                    f_log.write(f"[OK] {task['doc_id']} -> {is_rel}\n")
                f_log.flush()

                elapsed = time.time() - start
                speed = completed / elapsed if elapsed > 0 else 0
                eta = (len(tasks) - completed) / speed if speed > 0 else 0
                extra = f"relevant: {relevant} | ETA: {int(eta//60)}m{int(eta%60)}s"
                print(_progress_bar(completed, len(tasks), extra=extra), end="", flush=True)

    elapsed = time.time() - start
    print(f"\n\nPhase 2 done: {int(elapsed//60)}m{int(elapsed%60)}s")
    print(f"   Electrolyte relevant: {relevant}")
    print(f"   Errors: {errors}")

    # Summary
    summary = {
        "total_files": len(files),
        "new_tasks": len(tasks),
        "completed": completed,
        "electrolyte_relevant": relevant,
        "errors": errors,
        "elapsed_sec": round(elapsed, 1),
    }
    (output_dir / "electrolyte_run_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\nSummary saved to {output_dir / 'electrolyte_run_summary.json'}")


def main():
    parser = argparse.ArgumentParser(description="Extract electrolyte performance insights from literature.")
    parser.add_argument("--config", required=True, help="Path to config JSON")
    args = parser.parse_args()
    run_electrolyte_scan(Path(args.config))


if __name__ == "__main__":
    main()
