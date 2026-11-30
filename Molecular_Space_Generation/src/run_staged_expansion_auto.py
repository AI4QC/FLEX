from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

from .config import DEFAULT_LLM_PROVIDER, configured_llm_model
from .io_utils import path_exists, read_csv, recorded_path, resolve_io_path, write_json
from .orchestrate_staged_expansion import (
    _selected_csvs_for_stage,
    _space_analysis_methods,
    build_next_stage,
    check_stage,
)


def _path_mtime(path: Path) -> float:
    try:
        return Path(resolve_io_path(path)).stat().st_mtime
    except OSError:
        return 0.0


def _stage_space_label(path: Path) -> tuple[int, str]:
    match = re.match(r"stage_(\d+)_expanded", path.name)
    if match:
        return int(match.group(1)), path.name
    if path.name == "current_822":
        return 0, path.name
    return 9999, path.name


def _latest_stage_space(space_root: Path, stage_index: int) -> Optional[Path]:
    matches = sorted(
        space_root.glob(f"stage_{int(stage_index):02d}_expanded*"),
        key=_path_mtime,
        reverse=True,
    )
    return matches[0] if matches else None


def _existing_stage_spaces(repo_root: Path, max_stage_index: int) -> List[Path]:
    space_root = repo_root / "Molecular_Space_Definition" / "outputs" / "space_analysis"
    spaces: List[Path] = []
    current = space_root / "current_822"
    if path_exists(current):
        spaces.append(current)
    for idx in range(1, int(max_stage_index) + 1):
        stage_space = _latest_stage_space(space_root, idx)
        if stage_space is not None and path_exists(stage_space):
            spaces.append(stage_space)
    return sorted({path.resolve() for path in spaces}, key=_stage_space_label)


def _existing_selected_csvs(root_output_dir: Path, max_stage_index: int) -> List[Path]:
    selected: List[Path] = []
    seen: set[str] = set()
    for idx in range(1, int(max_stage_index) + 1):
        paths = _selected_csvs_for_stage(root_output_dir, idx)
        if not paths:
            continue
        paths = sorted(paths, key=_path_mtime, reverse=True)
        path = paths[0]
        real_key = str(Path(resolve_io_path(path)).resolve(strict=False)).lower()
        if real_key not in seen:
            selected.append(path)
            seen.add(real_key)
    return selected


def _run_command(command: List[str], *, cwd: Path, dry_run: bool) -> None:
    print(" ".join(str(part) for part in command), flush=True)
    if dry_run:
        return
    subprocess.run(command, cwd=str(cwd), check=True)


def _run_stage_command(command_path: Path, repo_root: Path, *, dry_run: bool) -> None:
    if not path_exists(command_path):
        if dry_run:
            print(f"[dry-run] would run stage command: {command_path}", flush=True)
            return
        raise FileNotFoundError(f"stage command not found: {command_path}")
    if os.name == "nt":
        command = [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(command_path),
        ]
    else:
        command = ["sh", str(command_path)]
    _run_command(command, cwd=repo_root, dry_run=dry_run)


def _stage_pending_count(stage_dir: Path) -> int:
    filtered_csv = stage_dir / "filtered" / "candidates_filtered.csv"
    if not path_exists(filtered_csv):
        return 0
    df = read_csv(filtered_csv)
    if df.empty or "pubchem_status" not in df.columns:
        return 0
    return int((df["pubchem_status"].fillna("").astype(str) == "pending").sum())


def _run_pending_recovery(
    *,
    repo_root: Path,
    stage_dir: Path,
    reference_space_dir: Path,
    target_unique: int,
    args: argparse.Namespace,
    dry_run: bool,
) -> Dict[str, object]:
    before = _stage_pending_count(stage_dir)
    result: Dict[str, object] = {
        "stage_dir": str(stage_dir),
        "reference_space_dir": str(reference_space_dir),
        "pending_before": before,
        "attempted": False,
        "pending_after": before,
    }
    if before <= 0:
        return result
    command = [
        sys.executable,
        "Molecular_Space_Generation\\run_generation.py",
        "--stage",
        "select",
        "--space-dir",
        str(reference_space_dir),
        "--seed-csv",
        str(reference_space_dir / "data" / "analysis_dataset.csv"),
        "--output-dir",
        str(stage_dir),
        "--target-unique",
        str(int(target_unique)),
        "--generator-backend",
        "llm",
        "--strategy-mode",
        "cluster",
        "--pubchem-validation",
        "on",
        "--pubchem-timeout-sec",
        str(float(args.pubchem_timeout_sec)),
        "--pubchem-max-retries",
        str(int(args.pubchem_max_retries)),
        "--pubchem-rate-limit-sec",
        str(float(args.pubchem_rate_limit_sec)),
        "--pubchem-workers",
        str(max(1, int(args.pubchem_workers))),
        "--pubchem-circuit-breaker-errors",
        str(int(args.pubchem_circuit_breaker_errors)),
        "--pubchem-circuit-breaker-cooldown-sec",
        str(float(args.pubchem_circuit_breaker_cooldown_sec)),
        "--filter-mode",
        "incremental",
        "--filter-retry-pending",
        "--filter-checkpoint-interval",
        "100",
        "--smiles-transformer-device",
        str(args.smiles_transformer_device),
        "--smiles-transformer-batch-size",
        str(max(1, int(args.smiles_transformer_batch_size))),
        "--resume",
        "--progress",
        "on",
        "--log-level",
        "INFO",
    ]
    print(
        f"[auto] recovering {before} PubChem-pending rows for {stage_dir.name} before building next space",
        flush=True,
    )
    _run_command(command, cwd=repo_root, dry_run=dry_run)
    result["attempted"] = True
    result["pending_after"] = before if dry_run else _stage_pending_count(stage_dir)
    return result


def _plot_fixed_reference_evolution(
    repo_root: Path,
    root_output_dir: Path,
    *,
    reference_space_dir: Path,
    stage_index: int,
    dry_run: bool,
) -> Optional[Path]:
    selected_csvs = _existing_selected_csvs(root_output_dir, stage_index)
    if not selected_csvs:
        return None
    output_dir = root_output_dir / "figures" / f"stage_{int(stage_index):02d}_fixed_reference_evolution"
    command = [
        sys.executable,
        "-m",
        "Molecular_Space_Generation.src.plot_fixed_reference_stage_evolution",
        "--reference-space",
        str(reference_space_dir),
    ]
    for selected in selected_csvs:
        match = re.search(r"stage_(\d+)_target_", str(selected).replace("\\", "/"))
        label = f"stage{match.group(1)}" if match else selected.parent.parent.name
        command.extend(["--selected", f"{label}={selected}"])
    command.extend(["--output-dir", str(output_dir)])
    _run_command(command, cwd=repo_root, dry_run=dry_run)
    return output_dir


def _prepare_completed_stage_space(
    *,
    repo_root: Path,
    root_output_dir: Path,
    completed_stage_dir: Path,
    completed_stage_index: int,
    args: argparse.Namespace,
) -> Dict[str, object]:
    return build_next_stage(
        repo_root=repo_root,
        original_jsonl=Path(args.original_jsonl).resolve(),
        root_output_dir=root_output_dir,
        current_stage_dir=completed_stage_dir,
        current_stage_index=completed_stage_index,
        next_stage_index=completed_stage_index + 1,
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


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run staged molecular-space expansion sequentially: build expanded space, "
            "run the next LLM generation stage, check it, and continue."
        )
    )
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--root-output-dir", required=True)
    parser.add_argument("--completed-stage-dir", required=True)
    parser.add_argument("--completed-stage-index", type=int, required=True)
    parser.add_argument("--final-stage-index", type=int, required=True)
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
    parser.add_argument("--run-space-analysis", action="store_true")
    parser.add_argument("--plot-evolution", action="store_true")
    parser.add_argument("--filter-retry-pending", action="store_true")
    parser.add_argument(
        "--post-stage-pending-recovery-attempts",
        type=int,
        default=1,
        help="Retry PubChem-pending rows this many times after each completed stage before building the next space.",
    )
    parser.add_argument("--refill-budget-mode", choices=["remaining", "stage_target", "fixed"], default="stage_target")
    parser.add_argument("--refill-min-budget", type=int, default=0)
    parser.add_argument("--refill-budget-multiplier", type=float, default=1.0)
    parser.add_argument("--stage-output-suffix", default="", help="Optional suffix for generated next-stage output directories.")
    parser.add_argument("--force-current", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    repo_root = Path(args.repo_root).resolve()
    root_output_dir = Path(args.root_output_dir).resolve()
    current_stage_dir = Path(args.completed_stage_dir).resolve()
    current_stage_index = int(args.completed_stage_index)
    final_stage_index = int(args.final_stage_index)
    manifest_path = root_output_dir / "staged_auto_run_manifest.json"

    if final_stage_index <= current_stage_index:
        raise SystemExit("--final-stage-index must be greater than --completed-stage-index")

    steps: List[Dict[str, object]] = []
    current_check = check_stage(current_stage_dir, int(args.min_selected))
    steps.append(
        {
            "stage_index": current_stage_index,
            "stage_dir": str(current_stage_dir),
            "check": current_check.__dict__,
            "role": "starting_completed_stage",
        }
    )
    if not current_check.ok and not args.force_current:
        if not args.dry_run:
            write_json({"ok": False, "steps": steps}, manifest_path)
        print(json.dumps({"ok": False, "steps": steps}, ensure_ascii=False, indent=2))
        raise SystemExit(2)

    recovery_attempts = max(0, int(args.post_stage_pending_recovery_attempts))
    if recovery_attempts > 0:
        current_reference = _latest_stage_space(
            repo_root / "Molecular_Space_Definition" / "outputs" / "space_analysis",
            max(current_stage_index - 1, 0),
        )
        if current_reference is not None:
            recovery_steps = []
            for _attempt in range(recovery_attempts):
                recovery = _run_pending_recovery(
                    repo_root=repo_root,
                    stage_dir=current_stage_dir,
                    reference_space_dir=current_reference,
                    target_unique=int(args.next_target_unique),
                    args=args,
                    dry_run=bool(args.dry_run),
                )
                recovery_steps.append(recovery)
                if int(recovery.get("pending_after", 0)) <= 0 or not bool(recovery.get("attempted", False)):
                    break
            current_check = check_stage(current_stage_dir, int(args.min_selected))
            steps[-1]["post_stage_pending_recovery"] = recovery_steps
            steps[-1]["check_after_recovery"] = current_check.__dict__
            if not current_check.ok and not args.force_current:
                if not args.dry_run:
                    write_json({"ok": False, "steps": steps}, manifest_path)
                print(json.dumps({"ok": False, "steps": steps}, ensure_ascii=False, indent=2))
                raise SystemExit(2)

    for next_stage_index in range(current_stage_index + 1, final_stage_index + 1):
        print(
            f"[auto] preparing stage {next_stage_index} from completed stage {current_stage_index}",
            flush=True,
        )
        next_stage = build_next_stage(
            repo_root=repo_root,
            original_jsonl=Path(args.original_jsonl).resolve(),
            root_output_dir=root_output_dir,
            current_stage_dir=current_stage_dir,
            current_stage_index=current_stage_index,
            next_stage_index=next_stage_index,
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
        plot_dir = None

        command_path = recorded_path(next_stage["next_command_path"], repo_root)
        _run_stage_command(command_path, repo_root, dry_run=bool(args.dry_run))

        completed_dir = recorded_path(next_stage["next_stage_dir"], repo_root).resolve()
        if args.dry_run:
            step = {
                "stage_index": next_stage_index,
                "stage_dir": str(completed_dir),
                "expanded_space_dir": next_stage.get("published_space_dir"),
                "command_path": str(command_path),
                "plot_dir": str(plot_dir) if plot_dir else "",
                "check": {"ok": True, "dry_run": True},
            }
            steps.append(step)
            print(json.dumps(step, ensure_ascii=False, indent=2), flush=True)
            break
        recovery_steps = []
        if recovery_attempts > 0:
            for _attempt in range(recovery_attempts):
                recovery = _run_pending_recovery(
                    repo_root=repo_root,
                    stage_dir=completed_dir,
                    reference_space_dir=recorded_path(next_stage["published_space_dir"], repo_root),
                    target_unique=int(args.next_target_unique),
                    args=args,
                    dry_run=bool(args.dry_run),
                )
                recovery_steps.append(recovery)
                if int(recovery.get("pending_after", 0)) <= 0 or not bool(recovery.get("attempted", False)):
                    break
        completed_check = check_stage(completed_dir, int(args.min_selected))
        completed_space = None
        if completed_check.ok and bool(args.run_space_analysis):
            completed_space = _prepare_completed_stage_space(
                repo_root=repo_root,
                root_output_dir=root_output_dir,
                completed_stage_dir=completed_dir,
                completed_stage_index=next_stage_index,
                args=args,
            )
        if args.plot_evolution and completed_check.ok:
            reference_space = (
                recorded_path(completed_space["published_space_dir"], repo_root)
                if completed_space is not None
                else recorded_path(next_stage["published_space_dir"], repo_root)
            )
            plot_dir = _plot_fixed_reference_evolution(
                repo_root,
                root_output_dir,
                reference_space_dir=reference_space,
                stage_index=next_stage_index,
                dry_run=bool(args.dry_run),
            )
        step = {
            "stage_index": next_stage_index,
            "stage_dir": str(completed_dir),
            "generation_reference_space_dir": next_stage.get("published_space_dir"),
            "completed_expanded_space_dir": (
                completed_space.get("published_space_dir") if completed_space is not None else ""
            ),
            "command_path": str(command_path),
            "plot_dir": str(plot_dir) if plot_dir else "",
            "post_stage_pending_recovery": recovery_steps,
            "check": completed_check.__dict__,
        }
        steps.append(step)
        if not args.dry_run:
            write_json({"ok": completed_check.ok, "steps": steps}, manifest_path)
        print(json.dumps(step, ensure_ascii=False, indent=2), flush=True)
        if not completed_check.ok:
            raise SystemExit(2)
        current_stage_dir = completed_dir
        current_stage_index = next_stage_index

    if args.plot_evolution:
        final_reference = _latest_stage_space(
            repo_root / "Molecular_Space_Definition" / "outputs" / "space_analysis",
            current_stage_index,
        )
        if final_reference is not None:
            _plot_fixed_reference_evolution(
                repo_root,
                root_output_dir,
                reference_space_dir=final_reference,
                stage_index=current_stage_index,
                dry_run=bool(args.dry_run),
            )

    result = {"ok": True, "steps": steps}
    if not args.dry_run:
        write_json(result, manifest_path)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
