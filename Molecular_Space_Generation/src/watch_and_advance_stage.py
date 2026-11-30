from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional

from .config import DEFAULT_LLM_PROVIDER, configured_llm_model
from .io_utils import path_exists, recorded_path, write_json
from .orchestrate_staged_expansion import _space_analysis_methods, build_next_stage, check_stage


def _normalize_match_text(text: str) -> str:
    return text.replace("\\", "/").lower()


def _powershell_json(command: str) -> object:
    completed = subprocess.run(
        ["powershell", "-NoProfile", "-Command", command],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0 or not completed.stdout.strip():
        return []
    return json.loads(completed.stdout)


def _list_generation_processes() -> List[Dict[str, object]]:
    if os.name != "nt":
        return []
    command = (
        "Get-CimInstance Win32_Process | "
        "Where-Object { $_.CommandLine -match 'run_generation\\.py' } | "
        "Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress"
    )
    data = _powershell_json(command)
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    return []


def _pid_is_running(pid: int) -> bool:
    if os.name == "nt":
        command = f"Get-Process -Id {int(pid)} -ErrorAction SilentlyContinue | Select-Object Id | ConvertTo-Json -Compress"
        return bool(_powershell_json(command))
    try:
        os.kill(int(pid), 0)
    except OSError:
        return False
    return True


def _find_matching_process(stage_dir: Path, explicit_match: str | None = None) -> Optional[Dict[str, object]]:
    match_texts = [explicit_match] if explicit_match else []
    match_texts.append(str(stage_dir))
    match_texts.append(str(stage_dir.resolve()))
    match_texts.append(stage_dir.name)
    normalized = [_normalize_match_text(text) for text in match_texts if text]
    for process in _list_generation_processes():
        command_line = _normalize_match_text(str(process.get("CommandLine", "")))
        if any(text in command_line for text in normalized):
            return process
    return None


def wait_for_stage_process(
    *,
    current_stage_dir: Path,
    pid: int | None,
    match_command: str | None,
    poll_sec: float,
    timeout_sec: float,
) -> Dict[str, object]:
    started_at = time.time()
    observed_pid: int | None = None
    observed_command = ""

    if pid is not None:
        observed_pid = int(pid)
        print(f"[watch] waiting for PID {observed_pid} to finish")
        while _pid_is_running(observed_pid):
            if timeout_sec > 0 and time.time() - started_at > timeout_sec:
                raise TimeoutError(f"timed out while waiting for PID {observed_pid}")
            time.sleep(max(1.0, float(poll_sec)))
        return {
            "waited": True,
            "pid": observed_pid,
            "command_line": observed_command,
            "elapsed_sec": round(time.time() - started_at, 3),
        }

    process = _find_matching_process(current_stage_dir, match_command)
    if process is None:
        print("[watch] no matching run_generation.py process found; running stage gate now")
        return {"waited": False, "pid": None, "command_line": "", "elapsed_sec": 0.0}

    observed_pid = int(process.get("ProcessId"))
    observed_command = str(process.get("CommandLine", ""))
    print(f"[watch] matched PID {observed_pid}; waiting for current stage to finish")
    while _pid_is_running(observed_pid):
        if timeout_sec > 0 and time.time() - started_at > timeout_sec:
            raise TimeoutError(f"timed out while waiting for PID {observed_pid}")
        time.sleep(max(1.0, float(poll_sec)))

    return {
        "waited": True,
        "pid": observed_pid,
        "command_line": observed_command,
        "elapsed_sec": round(time.time() - started_at, 3),
    }


def _start_next_stage(command_path: Path, repo_root: Path) -> Dict[str, object]:
    if not path_exists(command_path):
        raise FileNotFoundError(f"next-stage command file was not found: {command_path}")
    if os.name == "nt":
        completed = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                (
                    "Start-Process powershell "
                    f"-ArgumentList '-NoProfile -ExecutionPolicy Bypass -File \"{command_path}\"' "
                    f"-WorkingDirectory \"{repo_root}\" "
                    "-WindowStyle Normal -PassThru | Select-Object -ExpandProperty Id"
                ),
            ],
            cwd=str(repo_root),
            text=True,
            capture_output=True,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(completed.stderr.strip() or "failed to start next stage")
        started_pid = int(completed.stdout.strip()) if completed.stdout.strip().isdigit() else None
        return {"started": True, "pid": started_pid, "command_path": str(command_path)}
    else:
        process = subprocess.Popen(["sh", str(command_path)], cwd=str(repo_root))
        return {"started": True, "pid": process.pid, "command_path": str(command_path)}


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Wait for the current generation process to finish, check the completed stage, "
            "then prepare the next staged-expansion command."
        )
    )
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--root-output-dir", required=True)
    parser.add_argument("--current-stage-dir", required=True)
    parser.add_argument("--current-stage-index", type=int, required=True)
    parser.add_argument("--next-stage-index", type=int, required=True)
    parser.add_argument("--next-target-unique", type=int, default=2000)
    parser.add_argument("--min-selected", type=int, default=2000)
    parser.add_argument("--original-jsonl", required=True)
    parser.add_argument("--model", default=configured_llm_model())
    parser.add_argument("--llm-provider", default=DEFAULT_LLM_PROVIDER)
    parser.add_argument("--llm-workers", type=int, default=6)
    parser.add_argument("--pubchem-timeout-sec", type=float, default=15.0)
    parser.add_argument("--pubchem-max-retries", type=int, default=3)
    parser.add_argument("--pubchem-rate-limit-sec", type=float, default=0.25)
    parser.add_argument("--pubchem-workers", type=int, default=4)
    parser.add_argument("--pubchem-stage-recovery-attempts", type=int, default=2)
    parser.add_argument("--pubchem-circuit-breaker-errors", type=int, default=0)
    parser.add_argument("--pubchem-circuit-breaker-cooldown-sec", type=float, default=300.0)
    parser.add_argument("--smiles-transformer-device", choices=["auto", "cpu", "cuda"], default="cpu")
    parser.add_argument("--smiles-transformer-batch-size", type=int, default=128)
    parser.add_argument("--space-analysis-device", choices=["auto", "cpu", "cuda"], default="cpu")
    parser.add_argument("--space-analysis-batch-size", type=int, default=128)
    parser.add_argument(
        "--space-analysis-methods",
        default="smiles_transformer",
        help="Comma/space separated methods for staged space analysis. Default: smiles_transformer.",
    )
    parser.add_argument("--filter-retry-pending", action="store_true")
    parser.add_argument("--refill-budget-mode", choices=["remaining", "stage_target", "fixed"], default="stage_target")
    parser.add_argument("--refill-min-budget", type=int, default=0)
    parser.add_argument("--refill-budget-multiplier", type=float, default=1.0)
    parser.add_argument("--stage-output-suffix", default="", help="Optional suffix for generated next-stage output directories.")
    parser.add_argument("--run-space-analysis", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true", help="Prepare the next stage even if the stage gate fails.")
    parser.add_argument("--pid", type=int, default=None, help="Specific run_generation.py process ID to wait for.")
    parser.add_argument("--match-command", default=None, help="Extra command-line substring used to match the active process.")
    parser.add_argument("--poll-sec", type=float, default=60.0)
    parser.add_argument("--timeout-sec", type=float, default=0.0, help="0 means wait indefinitely.")
    parser.add_argument("--auto-start-next", action="store_true", help="Start the generated next-stage PowerShell command.")
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    repo_root = Path(args.repo_root).resolve()
    root_output_dir = Path(args.root_output_dir).resolve()
    current_stage_dir = Path(args.current_stage_dir).resolve()

    try:
        wait_result = wait_for_stage_process(
            current_stage_dir=current_stage_dir,
            pid=args.pid,
            match_command=args.match_command,
            poll_sec=float(args.poll_sec),
            timeout_sec=float(args.timeout_sec),
        )
    except TimeoutError as exc:
        result = {
            "wait": {
                "ok": False,
                "error": str(exc),
                "current_stage_dir": str(current_stage_dir),
            }
        }
        manifest_path = root_output_dir / "stage_watch_manifest.json"
        if not args.dry_run:
            write_json(result, manifest_path)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        raise SystemExit(3) from None

    check = check_stage(current_stage_dir, int(args.min_selected))
    result: Dict[str, object] = {
        "wait": wait_result,
        "stage_check": {
            "ok": check.ok,
            "selected_count": check.selected_count,
            "unique_smiles_count": check.unique_smiles_count,
            "pubchem_found_count": check.pubchem_found_count,
            "rule_pass_count": check.rule_pass_count,
            "reasons": check.reasons,
        },
    }

    if not check.ok and not args.force:
        manifest_path = root_output_dir / "stage_watch_manifest.json"
        if not args.dry_run:
            write_json(result, manifest_path)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        raise SystemExit(2)

    next_stage = build_next_stage(
        repo_root=repo_root,
        original_jsonl=Path(args.original_jsonl).resolve(),
        root_output_dir=root_output_dir,
        current_stage_dir=current_stage_dir,
        current_stage_index=int(args.current_stage_index),
        next_stage_index=int(args.next_stage_index),
        next_target_unique=int(args.next_target_unique),
        model=str(args.model),
        llm_provider=str(args.llm_provider),
        llm_workers=int(args.llm_workers),
        pubchem_timeout_sec=float(args.pubchem_timeout_sec),
        pubchem_max_retries=int(args.pubchem_max_retries),
        pubchem_rate_limit_sec=float(args.pubchem_rate_limit_sec),
        pubchem_workers=max(1, int(args.pubchem_workers)),
        pubchem_stage_recovery_attempts=max(0, int(args.pubchem_stage_recovery_attempts)),
        pubchem_circuit_breaker_errors=int(args.pubchem_circuit_breaker_errors),
        pubchem_circuit_breaker_cooldown_sec=float(args.pubchem_circuit_breaker_cooldown_sec),
        smiles_transformer_device=str(args.smiles_transformer_device),
        smiles_transformer_batch_size=max(1, int(args.smiles_transformer_batch_size)),
        space_analysis_device=str(args.space_analysis_device),
        space_analysis_batch_size=max(1, int(args.space_analysis_batch_size)),
        space_analysis_methods=_space_analysis_methods(args.space_analysis_methods),
        filter_retry_pending=bool(args.filter_retry_pending),
        refill_budget_mode=str(args.refill_budget_mode),
        refill_min_budget=max(0, int(args.refill_min_budget)),
        refill_budget_multiplier=max(0.0, float(args.refill_budget_multiplier)),
        stage_output_suffix=str(args.stage_output_suffix),
        run_space_analysis=bool(args.run_space_analysis),
        dry_run=bool(args.dry_run),
    )
    result["next_stage"] = next_stage

    if args.auto_start_next and not args.dry_run:
        result["auto_start"] = _start_next_stage(recorded_path(next_stage["next_command_path"], repo_root), repo_root)
    else:
        result["auto_start"] = {"started": False}

    manifest_path = root_output_dir / "stage_watch_manifest.json"
    if not args.dry_run:
        write_json(result, manifest_path)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
