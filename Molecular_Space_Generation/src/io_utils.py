from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Iterable, List

import pandas as pd


REPO_ROOT = Path(__file__).resolve().parents[2]


def record_path(path: Path, root: Path = REPO_ROOT) -> str:
    """Render a path for *recording* in an artifact, as `resolve_io_path` renders one
    for *opening* a file.

    A provenance record is read on machines other than the one that wrote it, so an
    absolute path records the author's disk rather than the input's identity. These
    files carried entries like `C:\\Users\\<name>\\...`, which tells a later reader
    nothing they can act on and is wrong everywhere except one workstation.
    `docs/repository_conventions.md` already asks for the opposite.

    Repo-relative with forward slashes, so a record written on Windows reads the
    same on any platform. A target outside the repository keeps its absolute path:
    there is nothing relative to say about it, and dropping the location would lose
    more than an unportable one costs.
    """
    resolved = Path(path).resolve(strict=False)
    try:
        return resolved.relative_to(root).as_posix()
    except ValueError:
        return str(resolved)


def recorded_path(value: object, root: Path = REPO_ROOT) -> Path:
    """Turn a value written by `record_path` back into a location to open.

    Absolute values pass through unchanged, so stage manifests already on disk -
    written before paths were recorded relative - keep resolving to the same place.
    """
    candidate = Path(str(value))
    return candidate if candidate.is_absolute() else root / candidate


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
