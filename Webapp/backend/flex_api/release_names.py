"""Published review names from the release's canonical naming table."""

from __future__ import annotations

from csv import DictReader
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

from .config import REPO_ROOT


_INSTALLED_PATH = ("share", "flex", "naming_map.csv")
_REVIEW_LABEL_PREFIXES = {
    "first-round-p0": ("B",),
    "second-round-p4": ("R2_", "R2-"),
}


def _naming_map_path() -> Path:
    for path in (REPO_ROOT / "data" / "naming_map.csv", REPO_ROOT.joinpath(*_INSTALLED_PATH)):
        if path.is_file():
            return path
    try:
        installed = distribution("flex")
    except PackageNotFoundError:
        pass
    else:
        for file in installed.files or ():
            if file.parts[-len(_INSTALLED_PATH) :] == _INSTALLED_PATH:
                path = Path(file.locate())
                if path.is_file():
                    return path
    raise FileNotFoundError("FLEX release data is missing data/naming_map.csv")


@lru_cache(maxsize=1)
def _names() -> dict[tuple[str, str], str]:
    names: dict[tuple[str, str], str] = {}
    with _naming_map_path().open(encoding="utf-8-sig", newline="") as handle:
        for row in DictReader(handle):
            key = (row["entity_type"], row["original_id"])
            if key in names:
                raise ValueError(f"Duplicate FLEX release name key: {key}")
            names[key] = row["published_name"]
    return names


def published_review_name(round_name: str) -> str | None:
    if round_name in _REVIEW_LABEL_PREFIXES:
        return _names().get(("review", round_name))
    return None


def published_candidate_name(round_name: str, blind_label: str) -> str | None:
    if blind_label.startswith(_REVIEW_LABEL_PREFIXES.get(round_name, ())):
        return _names().get(("candidate", blind_label))
    return None
