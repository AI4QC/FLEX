from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import List

import pandas as pd

from .config import DEFAULT_LLM_PROVIDER, configured_llm_model
from .io_utils import record_path, resolve_io_path


def _stage_targets(total_new: int, stage_size: int) -> List[int]:
    if total_new <= 0:
        return []
    stage_size = max(1, int(stage_size))
    targets: List[int] = []
    current = 0
    while current < total_new:
        current = min(current + stage_size, total_new)
        targets.append(current)
    return targets


def build_staged_plan(
    *,
    total_new: int,
    stage_size: int,
    root_output_dir: Path,
    original_seed_csv: Path,
    space_dir: Path,
    model: str,
    llm_provider: str = DEFAULT_LLM_PROVIDER,
    llm_base_url: str = "",
    llm_api_key_env: str = "",
) -> pd.DataFrame:
    rows = []
    previous_seed = original_seed_csv
    previous_selected_paths: List[str] = []
    for index, cumulative_target in enumerate(_stage_targets(total_new, stage_size), start=1):
        stage_dir = root_output_dir / f"stage_{index:02d}_target_{cumulative_target}"
        selected_csv = stage_dir / "final" / "candidates_selected_20k.csv"
        next_seed_csv = root_output_dir / "seed_spaces" / f"stage_{index:02d}_seed_basis.csv"
        rows.append(
            {
                "stage": index,
                "target_unique_new_this_stage": cumulative_target,
                "seed_csv": record_path(previous_seed),
                "output_dir": record_path(stage_dir),
                "selected_csv": record_path(selected_csv),
                "next_seed_csv": record_path(next_seed_csv),
                "previous_selected_csvs_for_next_seed": ";".join(previous_selected_paths + [str(selected_csv)]),
                "run_command": _run_command(
                    seed_csv=previous_seed,
                    space_dir=space_dir,
                    output_dir=stage_dir,
                    target_unique=cumulative_target,
                    model=model,
                    llm_provider=llm_provider,
                    llm_base_url=llm_base_url,
                    llm_api_key_env=llm_api_key_env,
                ),
                "build_next_seed_command": _build_seed_command(
                    original_seed_csv=original_seed_csv,
                    space_dir=space_dir,
                    selected_csvs=[Path(value) for value in previous_selected_paths + [str(selected_csv)]],
                    output_csv=next_seed_csv,
                    iteration=index,
                ),
            }
        )
        previous_selected_paths.append(str(selected_csv))
        previous_seed = next_seed_csv
    return pd.DataFrame(rows)


def _run_command(
    *,
    seed_csv: Path,
    space_dir: Path,
    output_dir: Path,
    target_unique: int,
    model: str,
    llm_provider: str,
    llm_base_url: str,
    llm_api_key_env: str,
) -> str:
    parts = [
        "python Molecular_Space_Generation\\run_generation.py",
        "--stage all",
        f'--space-dir "{space_dir}"',
        f'--seed-csv "{seed_csv}"',
        f'--output-dir "{output_dir}"',
        f"--target-unique {int(target_unique)}",
        "--generator-backend llm",
        "--selector-backend heuristic",
        "--strategy-mode cluster",
        "--adaptive-generation",
        "--adaptive-quota-mode dynamic",
        "--dynamic-depth-throttle",
        "--llm-raw-dedup",
        "--llm-workers 6",
        "--llm-max-retries 1",
        "--llm-timeout-sec 60",
        "--llm-rate-limit-sec 0.25",
        "--llm-max-tokens 4096",
        "--max-llm-rounds 40",
        "--pubchem-validation auto",
        "--pubchem-timeout-sec 12",
        "--pubchem-max-retries 1",
        "--pubchem-rate-limit-sec 0.80",
        "--filter-mode incremental",
        "--no-resume",
        f'--model "{model}"',
        f"--llm-provider {llm_provider}",
    ]
    if llm_base_url:
        parts.append(f'--llm-base-url "{llm_base_url}"')
    if llm_api_key_env:
        parts.append(f"--llm-api-key-env {llm_api_key_env}")
    return " `\n  ".join(parts)


def _build_seed_command(
    *,
    original_seed_csv: Path,
    space_dir: Path,
    selected_csvs: List[Path],
    output_csv: Path,
    iteration: int,
) -> str:
    parts = [
        "python -m Molecular_Space_Generation.src.build_iteration_seed_space",
        f'--original-seed-csv "{original_seed_csv}"',
        f'--space-dir "{space_dir}"',
    ]
    for selected_csv in selected_csvs:
        parts.append(f'--selected-csv "{selected_csv}"')
    parts.extend(
        [
            f'--output-csv "{output_csv}"',
            f"--iteration {int(iteration)}",
            f"--run-label staged_expansion_stage_{int(iteration):02d}",
        ]
    )
    return " `\n  ".join(parts)


def write_staged_plan(plan: pd.DataFrame, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "staged_expansion_plan.csv"
    json_path = output_dir / "staged_expansion_plan.json"
    md_path = output_dir / "staged_expansion_plan.md"
    plan.to_csv(resolve_io_path(csv_path), index=False)
    json_path.write_text(json.dumps(plan.to_dict(orient="records"), ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# Staged Expansion Plan", ""]
    for row in plan.to_dict(orient="records"):
        lines.append(f"## Stage {row['stage']} -> {row['target_unique_new_this_stage']} new selected")
        lines.append("")
        lines.append("Run:")
        lines.append("```powershell")
        lines.append(str(row["run_command"]))
        lines.append("```")
        lines.append("")
        lines.append("Build next seed basis after stage completion:")
        lines.append("```powershell")
        lines.append(str(row["build_next_seed_command"]))
        lines.append("```")
        lines.append("")
    md_path.write_text("\n".join(lines), encoding="utf-8")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create a multi-stage molecular expansion run plan.")
    parser.add_argument("--total-new", type=int, default=20000)
    parser.add_argument("--stage-size", type=int, default=2000)
    parser.add_argument("--root-output-dir", required=True)
    parser.add_argument("--original-seed-csv", required=True)
    parser.add_argument("--space-dir", required=True)
    parser.add_argument("--model", default=configured_llm_model())
    parser.add_argument("--llm-provider", default=DEFAULT_LLM_PROVIDER)
    parser.add_argument("--llm-base-url", default="")
    parser.add_argument("--llm-api-key-env", default="")
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    plan = build_staged_plan(
        total_new=int(args.total_new),
        stage_size=int(args.stage_size),
        root_output_dir=Path(args.root_output_dir).resolve(),
        original_seed_csv=Path(args.original_seed_csv).resolve(),
        space_dir=Path(args.space_dir).resolve(),
        model=str(args.model),
        llm_provider=str(args.llm_provider),
        llm_base_url=str(args.llm_base_url),
        llm_api_key_env=str(args.llm_api_key_env),
    )
    write_staged_plan(plan, Path(args.root_output_dir).resolve())
    print(json.dumps({"stages": int(len(plan)), "root_output_dir": str(Path(args.root_output_dir).resolve())}, ensure_ascii=False))


if __name__ == "__main__":
    main()
