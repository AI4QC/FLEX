"""Build one strict-valid accepted source per phase/part from ordered layers."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path


PART_RE = re.compile(r"p(\d{3})")
PHASE_ORDER = ("P0", "P1", "P2", "P3", "P4")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_layers(path: Path) -> dict[str, list[dict[str, str]]]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    phases = set(data)
    if not phases or not phases.issubset(PHASE_ORDER):
        raise ValueError("source config must contain a non-empty subset of P0-P4")
    return {phase: data[phase] for phase in PHASE_ORDER if phase in data}


def build_rows(
    layers_by_phase: dict[str, list[dict[str, str]]], expected_parts: int
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for phase, layers in layers_by_phase.items():
        accepted: dict[str, dict[str, object]] = {}
        for layer in layers:
            label = layer["label"]
            validation_dir = Path(layer["validation_dir"])
            selection_dir = Path(layer.get("selection_dir", validation_dir))
            for validation_path in sorted(validation_dir.glob("*.json")):
                if "validation" not in validation_path.name:
                    continue
                match = PART_RE.search(validation_path.name)
                if not match:
                    continue
                part = f"p{match.group(1)}"
                if part in accepted:
                    continue
                report = json.loads(validation_path.read_text(encoding="utf-8-sig"))
                if report.get("valid") is not True or int(report.get("error_count", 0) or 0):
                    continue
                selection_path = selection_dir / validation_path.name.replace(
                    ".validation.json", ".json"
                )
                if not selection_path.is_file():
                    raise FileNotFoundError(selection_path)
                accepted[part] = {
                    "phase": phase,
                    "part": part,
                    "source_layer": label,
                    "selection_path": selection_path.as_posix(),
                    "validation_path": validation_path.as_posix(),
                    "selected_count": report.get("selected_count"),
                    "selection_sha256": sha256(selection_path),
                    "validation_sha256": sha256(validation_path),
                }
        if len(accepted) != expected_parts:
            raise ValueError(
                f"{phase} has {len(accepted)} accepted parts; expected {expected_parts}"
            )
        rows.extend(accepted[part] for part in sorted(accepted))
    return rows


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model-tag", required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--expected-parts", type=int, default=212)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    rows = build_rows(load_layers(args.source_config), args.expected_parts)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.output_dir / "accepted_parts.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    manifest = {
        "status": "complete",
        "model_tag": args.model_tag,
        "model_id": args.model_id,
        "accepted_batch_count": len(rows),
        "phase_counts": {
            phase: sum(row["phase"] == phase for row in rows)
            for phase in PHASE_ORDER
            if phase in {row["phase"] for row in rows}
        },
        "accepted_parts_csv": csv_path.as_posix(),
        "accepted_parts_csv_sha256": sha256(csv_path),
        "all_parts_unique_and_valid": len(
            {(row["phase"], row["part"]) for row in rows}
        ) == len(rows),
    }
    (args.output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False))


if __name__ == "__main__":
    main()
