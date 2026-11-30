from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List


from .build_expanded_space_input import build_expanded_space_input
from .config import DEFAULT_LLM_PROVIDER, configured_llm_model
from .io_utils import mkdir_path, path_exists, read_csv, record_path, resolve_io_path, write_json
from .publish_generation_space import publish_generation_space


@dataclass(frozen=True)
class StageCheck:
    ok: bool
    selected_count: int
    unique_smiles_count: int
    pubchem_found_count: int
    rule_pass_count: int
    reasons: List[str]


def _selected_csv(stage_dir: Path) -> Path:
    return stage_dir / "final" / "candidates_selected_20k.csv"


def _stage_index_from_selected_csv(path: Path) -> int | None:
    match = re.search(r"stage_(\d+)_target_", str(path).replace("\\", "/"))
    if not match:
        return None
    return int(match.group(1))


def _same_path(left: Path, right: Path) -> bool:
    try:
        return left.resolve() == right.resolve()
    except OSError:
        return left.absolute() == right.absolute()


def _path_mtime(path: Path) -> float:
    try:
        return Path(resolve_io_path(path)).stat().st_mtime
    except OSError:
        return 0.0


def _is_link_dir(path: Path) -> bool:
    is_junction = getattr(path, "is_junction", None)
    return bool(path.is_symlink() or (is_junction is not None and is_junction()))


def _selected_csvs_for_stage(root_output_dir: Path, stage_index: int) -> List[Path]:
    candidates: List[Path] = []
    seen_real: set[str] = set()
    prefix = f"stage_{int(stage_index):02d}_target_"
    for stage_dir in sorted(root_output_dir.iterdir(), key=lambda item: item.name):
        if not stage_dir.name.startswith(prefix):
            continue
        selected = _selected_csv(stage_dir)
        if not path_exists(selected):
            continue
        real_key = str(selected.resolve(strict=False)).lower()
        if real_key not in seen_real:
            candidates.append(selected)
            seen_real.add(real_key)
    return sorted(
        candidates,
        key=lambda path: (
            1 if _is_link_dir(path.parent.parent) else 0,
            -_path_mtime(path),
            path.parent.parent.name,
        ),
    )


def _selected_csvs_for_expanded_space(
    *,
    root_output_dir: Path,
    current_stage_dir: Path,
    current_stage_index: int,
) -> List[Path]:
    selected_csvs: List[Path] = []
    current_selected = _selected_csv(current_stage_dir)
    for idx in range(1, int(current_stage_index)):
        stage_paths = _selected_csvs_for_stage(root_output_dir, idx)
        if not stage_paths:
            raise FileNotFoundError(
                f"Missing selected CSV for prior stage {idx:02d} under {root_output_dir}. "
                "Cannot build a complete expanded stage space."
            )
        if len(stage_paths) > 1:
            stage_paths = sorted(stage_paths, key=_path_mtime, reverse=True)
        selected_csvs.append(stage_paths[0])
    if not path_exists(current_selected):
        raise FileNotFoundError(f"Missing selected CSV for current stage: {current_selected}")
    selected_csvs.append(current_selected)
    return selected_csvs


def check_stage(stage_dir: Path, min_selected: int) -> StageCheck:
    selected_csv = _selected_csv(stage_dir)
    reasons: List[str] = []
    if not path_exists(selected_csv):
        return StageCheck(False, 0, 0, 0, 0, [f"missing selected CSV: {selected_csv}"])

    df = read_csv(selected_csv)
    selected_count = int(len(df))
    unique_smiles_count = int(df["smiles_canonical"].dropna().astype(str).nunique()) if "smiles_canonical" in df else 0
    pubchem_found_count = int((df["pubchem_status"].astype(str) == "found").sum()) if "pubchem_status" in df else 0
    rule_pass_count = (
        int(df["rule_pass"].astype(str).str.lower().isin({"true", "1"}).sum())
        if "rule_pass" in df
        else 0
    )

    if selected_count < int(min_selected):
        reasons.append(f"selected_count {selected_count} < min_selected {int(min_selected)}")
    if unique_smiles_count != selected_count:
        reasons.append(f"unique_smiles_count {unique_smiles_count} != selected_count {selected_count}")
    if pubchem_found_count != selected_count:
        reasons.append(f"pubchem_found_count {pubchem_found_count} != selected_count {selected_count}")
    if rule_pass_count != selected_count:
        reasons.append(f"rule_pass_count {rule_pass_count} != selected_count {selected_count}")

    return StageCheck(
        ok=not reasons,
        selected_count=selected_count,
        unique_smiles_count=unique_smiles_count,
        pubchem_found_count=pubchem_found_count,
        rule_pass_count=rule_pass_count,
        reasons=reasons,
    )


def _run_command(command: List[str], *, cwd: Path, dry_run: bool) -> None:
    print(" ".join(command))
    if dry_run:
        return
    subprocess.run(command, cwd=str(cwd), check=True)


def _published_space_ready(space_dir: Path) -> bool:
    data_dir = space_dir / "data"
    required = [
        data_dir / "analysis_dataset.csv",
        data_dir / "method_summary.json",
        data_dir / "st" / "smiles_transformer_projection.csv",
        data_dir / "st" / "smiles_transformer_cluster_summary.csv",
    ]
    return all(path_exists(path) for path in required)


def _stage_label(stage_index: int, rows: int | None = None) -> str:
    if rows is None:
        return f"stage_{int(stage_index):02d}_expanded"
    return f"stage_{int(stage_index):02d}_expanded_{int(rows)}"


def _latest_published_stage_space(published_space_root: Path, stage_index: int) -> Path | None:
    matches = sorted(
        published_space_root.glob(f"stage_{int(stage_index):02d}_expanded*"),
        key=_path_mtime,
        reverse=True,
    )
    return matches[0] if matches else None


def _space_analysis_methods(value: str | List[str] | None) -> List[str]:
    if value is None:
        return ["smiles_transformer"]
    if isinstance(value, list):
        raw = value
    else:
        raw = re.split(r"[,\s]+", str(value).strip())
    methods = [item.strip() for item in raw if item and item.strip()]
    allowed = {"ecfp", "smiles_lm", "smiles_transformer", "gnn"}
    invalid = [item for item in methods if item not in allowed]
    if invalid:
        raise ValueError(f"Invalid space analysis methods: {invalid}. Allowed: {sorted(allowed)}")
    return methods or ["smiles_transformer"]


def _generation_command_text(
    *,
    space_dir: Path,
    seed_csv: Path,
    output_dir: Path,
    target_unique: int,
    model: str,
    llm_provider: str,
    llm_workers: int,
    pubchem_timeout_sec: float,
    pubchem_max_retries: int,
    pubchem_rate_limit_sec: float,
    pubchem_workers: int,
    pubchem_stage_recovery_attempts: int,
    pubchem_circuit_breaker_errors: int,
    pubchem_circuit_breaker_cooldown_sec: float,
    smiles_transformer_device: str,
    smiles_transformer_batch_size: int,
    filter_retry_pending: bool,
    refill_budget_mode: str,
    refill_min_budget: int,
    refill_budget_multiplier: float,
) -> str:
    parts = [
        "python Molecular_Space_Generation\\run_generation.py",
        "--stage all",
        f'--space-dir "{space_dir}"',
        f'--seed-csv "{seed_csv}"',
        f'--output-dir "{output_dir}"',
        f"--target-unique {int(target_unique)}",
        "--generator-backend llm",
        f"--llm-provider {llm_provider}",
        f'--model "{model}"',
        "--strategy-mode cluster",
        "--adaptive-generation",
        "--adaptive-quota-mode dynamic",
        f"--refill-budget-mode {refill_budget_mode}",
        f"--refill-min-budget {int(refill_min_budget)}",
        f"--refill-budget-multiplier {float(refill_budget_multiplier):g}",
        "--adaptive-budget-mode balanced",
        f"--llm-workers {int(llm_workers)}",
        "--llm-max-tokens 3500",
        "--llm-timeout-sec 90",
        "--llm-max-retries 3",
        "--llm-retry-base-sec 5",
        "--llm-rate-limit-sec 2",
        "--max-llm-rounds 50",
        "--max-candidates-per-prompt 12",
        "--prompt-seed-batch-size 12",
        "--llm-raw-dedup",
        "--pubchem-validation on",
        f"--pubchem-timeout-sec {float(pubchem_timeout_sec):g}",
        f"--pubchem-max-retries {int(pubchem_max_retries)}",
        f"--pubchem-rate-limit-sec {float(pubchem_rate_limit_sec):g}",
        f"--pubchem-workers {int(pubchem_workers)}",
        f"--pubchem-stage-recovery-attempts {int(pubchem_stage_recovery_attempts)}",
        f"--pubchem-circuit-breaker-errors {int(pubchem_circuit_breaker_errors)}",
        f"--pubchem-circuit-breaker-cooldown-sec {float(pubchem_circuit_breaker_cooldown_sec):g}",
        "--filter-checkpoint-interval 200",
        f"--smiles-transformer-device {smiles_transformer_device}",
        f"--smiles-transformer-batch-size {int(smiles_transformer_batch_size)}",
        "--filter-mode incremental",
        "--filter-retry-pending" if filter_retry_pending else "--no-filter-retry-pending",
        "--resume",
        "--progress on",
        "--log-level INFO",
    ]
    return " `\n  ".join(parts)


def build_next_stage(
    *,
    repo_root: Path,
    original_jsonl: Path,
    root_output_dir: Path,
    current_stage_dir: Path,
    current_stage_index: int,
    next_stage_index: int,
    next_target_unique: int,
    model: str,
    llm_provider: str,
    llm_workers: int,
    pubchem_timeout_sec: float,
    pubchem_max_retries: int,
    pubchem_rate_limit_sec: float,
    pubchem_workers: int,
    pubchem_stage_recovery_attempts: int,
    pubchem_circuit_breaker_errors: int,
    pubchem_circuit_breaker_cooldown_sec: float,
    smiles_transformer_device: str,
    smiles_transformer_batch_size: int,
    space_analysis_device: str,
    space_analysis_batch_size: int,
    space_analysis_methods: List[str],
    filter_retry_pending: bool,
    refill_budget_mode: str,
    refill_min_budget: int,
    refill_budget_multiplier: float,
    stage_output_suffix: str,
    run_space_analysis: bool,
    dry_run: bool,
) -> Dict[str, object]:
    selected_csvs = _selected_csvs_for_expanded_space(
        root_output_dir=root_output_dir,
        current_stage_dir=current_stage_dir,
        current_stage_index=current_stage_index,
    )

    space_inputs_dir = root_output_dir / "space_inputs"
    raw_space_runs_dir = repo_root / "Molecular_Space_Definition" / "outputs" / "space_analysis_runs"
    published_space_root = repo_root / "Molecular_Space_Definition" / "outputs" / "space_analysis"

    initial_label = _stage_label(current_stage_index)
    output_jsonl = space_inputs_dir / f"{initial_label}.jsonl"
    output_csv = space_inputs_dir / f"{initial_label}.csv"
    rows = []
    if not dry_run:
        rows = build_expanded_space_input(
            original_jsonl=original_jsonl,
            selected_csvs=selected_csvs,
            output_jsonl=output_jsonl,
            output_csv=output_csv,
            stage_label=initial_label,
        )
        final_label = _stage_label(current_stage_index, len(rows))
        final_jsonl = space_inputs_dir / f"{final_label}.jsonl"
        final_csv = space_inputs_dir / f"{final_label}.csv"
        if final_jsonl != output_jsonl:
            output_jsonl.replace(final_jsonl)
            output_csv.replace(final_csv)
            manifest = output_jsonl.with_suffix(".manifest.json")
            if path_exists(manifest):
                manifest.replace(final_jsonl.with_suffix(".manifest.json"))
            output_jsonl = final_jsonl
            output_csv = final_csv
    final_label = _stage_label(current_stage_index, len(rows)) if rows else initial_label
    raw_space_dir = raw_space_runs_dir / f"{final_label}_raw"
    published_space_dir = published_space_root / final_label
    if dry_run:
        existing_space = _latest_published_stage_space(published_space_root, current_stage_index)
        if existing_space is not None and _published_space_ready(existing_space):
            published_space_dir = existing_space
            raw_space_dir = raw_space_runs_dir / f"{existing_space.name}_raw"

    if run_space_analysis and _published_space_ready(published_space_dir):
        print(f"Reusing existing published space: {published_space_dir}")
    elif run_space_analysis:
        _run_command(
            [
                sys.executable,
                "Molecular_Space_Definition\\run_space_analysis.py",
                "--seed-jsonl",
                str(output_jsonl),
                "--output-dir",
                str(raw_space_dir),
                "--methods",
                *space_analysis_methods,
                "--use-umap",
                "--use-hdbscan",
                "--max-hdbscan-clusters",
                "30",
                "--device",
                str(space_analysis_device),
                "--batch-size",
                str(int(space_analysis_batch_size)),
                "--log-level",
                "INFO",
            ],
            cwd=repo_root,
            dry_run=dry_run,
        )
        if not dry_run:
            publish_generation_space(raw_space_dir, published_space_dir)

    suffix = str(stage_output_suffix or "").strip()
    if suffix and not suffix.startswith("_"):
        suffix = f"_{suffix}"
    next_stage_dir = root_output_dir / f"stage_{int(next_stage_index):02d}_target_{int(next_target_unique)}{suffix}"
    next_command = _generation_command_text(
        space_dir=published_space_dir,
        seed_csv=published_space_dir / "data" / "analysis_dataset.csv",
        output_dir=next_stage_dir,
        target_unique=next_target_unique,
        model=model,
        llm_provider=llm_provider,
        llm_workers=llm_workers,
        pubchem_timeout_sec=pubchem_timeout_sec,
        pubchem_max_retries=pubchem_max_retries,
        pubchem_rate_limit_sec=pubchem_rate_limit_sec,
        pubchem_workers=pubchem_workers,
        pubchem_stage_recovery_attempts=pubchem_stage_recovery_attempts,
        pubchem_circuit_breaker_errors=pubchem_circuit_breaker_errors,
        pubchem_circuit_breaker_cooldown_sec=pubchem_circuit_breaker_cooldown_sec,
        smiles_transformer_device=smiles_transformer_device,
        smiles_transformer_batch_size=smiles_transformer_batch_size,
        filter_retry_pending=filter_retry_pending,
        refill_budget_mode=refill_budget_mode,
        refill_min_budget=refill_min_budget,
        refill_budget_multiplier=refill_budget_multiplier,
    )
    command_path = root_output_dir / "commands" / f"run_stage_{int(next_stage_index):02d}.ps1"
    if not dry_run:
        mkdir_path(command_path.parent)
        with open(resolve_io_path(command_path), "w", encoding="utf-8") as handle:
            handle.write(next_command + "\n")

    return {
        "selected_csvs": [record_path(path) for path in selected_csvs],
        "expanded_jsonl": record_path(output_jsonl),
        "expanded_csv": record_path(output_csv),
        "raw_space_dir": record_path(raw_space_dir),
        "published_space_dir": record_path(published_space_dir),
        "next_stage_dir": record_path(next_stage_dir),
        "next_command_path": record_path(command_path),
        "next_command": next_command,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Check a completed generation stage and prepare the next staged expansion run.")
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
    parser.add_argument("--force", action="store_true", help="Build the next stage even if min-selected check fails.")
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    repo_root = Path(args.repo_root).resolve()
    root_output_dir = Path(args.root_output_dir).resolve()
    current_stage_dir = Path(args.current_stage_dir).resolve()

    check = check_stage(current_stage_dir, int(args.min_selected))
    result: Dict[str, object] = {
        "stage_check": {
            "ok": check.ok,
            "selected_count": check.selected_count,
            "unique_smiles_count": check.unique_smiles_count,
            "pubchem_found_count": check.pubchem_found_count,
            "rule_pass_count": check.rule_pass_count,
            "reasons": check.reasons,
        }
    }
    if not check.ok and not args.force:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        raise SystemExit(2)

    result["next_stage"] = build_next_stage(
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
    manifest_path = root_output_dir / "stage_orchestration_manifest.json"
    if not args.dry_run:
        write_json(result, manifest_path)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
