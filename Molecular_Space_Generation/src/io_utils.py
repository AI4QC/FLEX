from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Iterable, List

import pandas as pd


def resolve_io_path(path: Path) -> str:
    text = str(path)
    if os.name != "nt":
        return text
    if text.startswith("\\\\?\\"):
        return text
    absolute = str(path.resolve(strict=False))
    if absolute.startswith("\\\\?\\"):
        return absolute
    return "\\\\?\\" + absolute


def path_exists(path: Path) -> bool:
    return os.path.exists(resolve_io_path(path))


def mkdir_path(path: Path) -> None:
    os.makedirs(resolve_io_path(path), exist_ok=True)


def read_json(path: Path) -> Dict[str, Any]:
    with open(resolve_io_path(path), "r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def write_json(data: Dict[str, Any], path: Path) -> None:
    mkdir_path(path.parent)
    with open(resolve_io_path(path), "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)


def write_jsonl(records: Iterable[Dict[str, Any]], path: Path) -> None:
    mkdir_path(path.parent)
    with open(resolve_io_path(path), "w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def append_jsonl(record: Dict[str, Any], path: Path) -> None:
    mkdir_path(path.parent)
    with open(resolve_io_path(path), "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not path_exists(path):
        return rows
    with open(resolve_io_path(path), "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(resolve_io_path(path))


def write_csv(df: pd.DataFrame, path: Path) -> None:
    mkdir_path(path.parent)
    df.to_csv(resolve_io_path(path), index=False)


def write_markdown(text: str, path: Path) -> None:
    mkdir_path(path.parent)
    with open(resolve_io_path(path), "w", encoding="utf-8") as handle:
        handle.write(text)
