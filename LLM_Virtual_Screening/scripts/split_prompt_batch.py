"""Split a prompt batch into deterministic JSONL/CSV sub-batches."""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BATCH_DIR = ROOT / "LLM_Virtual_Screening/data/prompt_batches"


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        records = [json.loads(line) for line in handle if line.strip()]
    if not records:
        raise ValueError(f"no records found in {path}")
    return records


def write_jsonl(records: list[dict[str, Any]], path: Path) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_csv_rows(path: Path | None) -> tuple[list[str], list[dict[str, str]]]:
    if path is None or not path.exists():
        return [], []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def write_csv_rows(fieldnames: list[str], rows: list[dict[str, str]], path: Path) -> None:
    if not rows or not fieldnames:
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-id", default=None)
    parser.add_argument("--batch-jsonl", type=Path, default=None)
    parser.add_argument("--batch-csv", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_BATCH_DIR)
    parser.add_argument("--chunk-size", type=int, default=100)
    parser.add_argument("--shuffle", action="store_true")
    parser.add_argument("--random-seed", type=int, default=20260615)
    return parser.parse_args()


def resolve_inputs(args: argparse.Namespace) -> tuple[str, Path, Path | None]:
    batch_jsonl = args.batch_jsonl
    if batch_jsonl is None:
        if not args.batch_id:
            raise ValueError("provide either --batch-id or --batch-jsonl")
        batch_jsonl = DEFAULT_BATCH_DIR / f"{args.batch_id}.jsonl"
    if not batch_jsonl.exists():
        raise FileNotFoundError(batch_jsonl)
    batch_id = args.batch_id or batch_jsonl.stem
    batch_csv = args.batch_csv
    if batch_csv is None:
        inferred = batch_jsonl.with_suffix(".csv")
        batch_csv = inferred if inferred.exists() else None
    elif not batch_csv.exists():
        raise FileNotFoundError(batch_csv)
    return batch_id, batch_jsonl, batch_csv


def main() -> None:
    args = parse_args()
    if args.chunk_size < 10:
        raise ValueError("--chunk-size should be at least 10")
    batch_id, batch_jsonl, batch_csv = resolve_inputs(args)
    records = read_jsonl(batch_jsonl)
    fieldnames, csv_rows = read_csv_rows(batch_csv)
    if csv_rows and len(csv_rows) != len(records):
        raise ValueError("CSV and JSONL record counts differ")
    if args.shuffle:
        indices = list(range(len(records)))
        random.Random(args.random_seed).shuffle(indices)
        records = [records[i] for i in indices]
        if csv_rows:
            csv_rows = [csv_rows[i] for i in indices]

    args.output_dir.mkdir(parents=True, exist_ok=True)
    n_parts = math.ceil(len(records) / args.chunk_size)
    parts: list[dict[str, Any]] = []
    for part_index in range(n_parts):
        start = part_index * args.chunk_size
        end = min(start + args.chunk_size, len(records))
        part_id = f"{batch_id}_p{part_index + 1:02d}"
        jsonl_path = args.output_dir / f"{part_id}.jsonl"
        csv_path = args.output_dir / f"{part_id}.csv"
        manifest_path = args.output_dir / f"{part_id}_manifest.json"
        part_records = records[start:end]
        write_jsonl(part_records, jsonl_path)
        if csv_rows:
            write_csv_rows(fieldnames, csv_rows[start:end], csv_path)
        manifest = {
            "part_id": part_id,
            "source_batch_id": batch_id,
            "source_batch_jsonl": str(batch_jsonl),
            "source_batch_csv": str(batch_csv) if batch_csv else None,
            "part_index": part_index + 1,
            "part_count": n_parts,
            "chunk_size": args.chunk_size,
            "shuffle": args.shuffle,
            "random_seed": args.random_seed if args.shuffle else None,
            "record_count": len(part_records),
            "jsonl_output": str(jsonl_path),
            "csv_output": str(csv_path) if csv_rows else None,
            "candidate_ids": [str(record.get("candidate_id", "")) for record in part_records],
        }
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        parts.append(manifest)

    split_manifest = {
        "source_batch_id": batch_id,
        "source_batch_jsonl": str(batch_jsonl),
        "source_batch_csv": str(batch_csv) if batch_csv else None,
        "record_count": len(records),
        "chunk_size": args.chunk_size,
        "shuffle": args.shuffle,
        "random_seed": args.random_seed if args.shuffle else None,
        "part_count": n_parts,
        "parts": [
            {k: part[k] for k in ("part_id", "record_count", "jsonl_output", "csv_output")}
            for part in parts
        ],
    }
    (args.output_dir / f"{batch_id}_split_manifest.json").write_text(
        json.dumps(split_manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Split {len(records)} records into {n_parts} part(s)")


if __name__ == "__main__":
    main()
