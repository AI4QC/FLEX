"""Verify SHA-256 digests for files distributed in this repository.

The default checks the maintained manifests. Use ``--all`` to scan all JSON
manifests in the public tree. For the separately distributed cycling traces, use
``verify_paper_source_data.py`` to validate the external asset declarations and,
when the trace files are available, their downloaded bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[2]

PAPER_SOURCE_DATA_MANIFEST = "LLM_Virtual_Screening/data/source_data/manifest.json"

VERIFIED = (
    "LLM_Virtual_Screening/data/candidate_pool/candidate_pool_manifest.json",
    "LLM_Virtual_Screening/data/candidate_pool/candidate_pool_manifest_v004.json",
    "LLM_Virtual_Screening/data/dft_labels/processed/manifest.json",
    PAPER_SOURCE_DATA_MANIFEST,
    "LLM_Virtual_Screening/data/validation/curation_manifest.json",
    "LLM_Virtual_Screening/data/validation/manifest.json",
    "LLM_Virtual_Screening/prompts/committee/manifest.json",
    "LLM_Virtual_Screening/results/first_round/expert_review/manifest.json",
    "LLM_Virtual_Screening/results/second_round/manifest.json",
    "LLM_Virtual_Screening/results/second_round/figures/manifest.json",
    "LLM_Virtual_Screening/results/second_round/expert_review/manifest.json",
    "LLM_Virtual_Screening/results/comparisons/expert_review/manifest.json",
    "LLM_Virtual_Screening/results/committee/manifest.json",
    "LLM_Virtual_Screening/results/third_round/manifest.json",
)

HEX = re.compile(r"^[0-9a-f]{64}$", re.IGNORECASE)
PATH_KEYS = ("file", "filename", "name", "source", "csv", "jsonl")

OK = "ok"
MISMATCH = "mismatch"
LINE_ENDINGS = "line-endings"
ABSENT = "absent"


@dataclass(frozen=True)
class Result:
    manifest: str
    entry: str
    status: str
    expected: str = ""
    actual: str = ""

    @property
    def failed(self) -> bool:
        return self.status in (MISMATCH, LINE_ENDINGS, ABSENT)


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _as_crlf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


def _as_lf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def _line_endings_only(data: bytes, expected: str) -> bool:
    """True when the recorded digest matches this file under either line ending.

    Both directions matter. A file hashed on Windows and committed as LF is the
    case that produced 65 of the original failures; a file that gains CRLF later
    is the same defect running backwards, and calling that one a plain mismatch
    would send whoever reads the report looking for a content change that is not
    there."""
    return _digest(_as_crlf(data)) == expected or _digest(_as_lf(data)) == expected


def _verification_bytes(path: Path) -> bytes:
    """Use Git's canonical bytes when checkout conversion is the only change.

    `core.autocrlf` may materialize CRLF on Windows while the committed blob and
    its recorded digest correctly use LF. A real unstaged edit still verifies
    from the worktree and therefore still fails.
    """
    relative = path.relative_to(ROOT).as_posix()
    clean = subprocess.run(
        ["git", "diff", "--quiet", "--", relative],
        cwd=ROOT,
        check=False,
    ).returncode == 0
    if clean:
        indexed = subprocess.run(
            ["git", "show", f":{relative}"],
            cwd=ROOT,
            check=False,
            capture_output=True,
        )
        if indexed.returncode == 0:
            return indexed.stdout
    return path.read_bytes()


def _pairs(node: object, found: list[tuple[str, str]]) -> None:
    """Every (path, sha256) an object carries, whatever the manifest's shape."""
    if isinstance(node, dict):
        digest = path = None
        for key, value in node.items():
            if not isinstance(value, str):
                continue
            if HEX.match(value) and "sha" in key.lower():
                digest = value.lower()
            elif ("path" in key.lower() or key.lower() in PATH_KEYS) and (
                "/" in value or "\\" in value or "." in value
            ):
                path = value
        if digest and path:
            found.append((path, digest))
        for value in node.values():
            _pairs(value, found)
    elif isinstance(node, list):
        for value in node:
            _pairs(value, found)


def _locate(entry: str, manifest_dir: Path) -> Path | None:
    """Resolve an entry against the manifest's directory, then its parents.

    The manifest's own directory wins outright. Treating every base equally and
    calling two hits ambiguous reported `README.md` as missing from the
    second-round review manifest, when the copy sitting beside that manifest
    matched its digest exactly - there are READMEs at four levels above it. A
    relative path in a manifest means relative to the manifest, and only falls back
    to an ancestor because some of these files record repository-root paths.

    Exact joins only. Guessing by filename matches the wrong file.
    """
    entry = entry.replace("\\", "/")
    if entry.startswith("/") or re.match(r"^[A-Za-z]:", entry):
        candidate = Path(entry)
        return candidate if candidate.is_file() else None
    beside = manifest_dir / entry
    if beside.is_file():
        return beside
    bases = []
    current = manifest_dir
    while current != ROOT and ROOT in current.parents:
        current = current.parent
        bases.append(current)
    hits = [base / entry for base in bases if (base / entry).is_file()]
    return hits[0] if len(hits) == 1 else None


def verify(manifest: Path) -> list[Result]:
    name = manifest.relative_to(ROOT).as_posix()
    payload = json.loads(manifest.read_text(encoding="utf-8-sig"))
    if name == PAPER_SOURCE_DATA_MANIFEST:
        # The paper source-data verifier checks these declarations and trace files.
        payload.pop("external_exports", None)
    pairs: list[tuple[str, str]] = []
    _pairs(payload, pairs)

    results: list[Result] = []
    for entry, expected in pairs:
        target = _locate(entry, manifest.parent)
        if target is None:
            results.append(Result(name, entry, ABSENT))
            continue
        data = _verification_bytes(target)
        actual = _digest(data)
        if actual == expected:
            results.append(Result(name, entry, OK, expected, actual))
        elif _line_endings_only(data, expected):
            # Worth naming rather than lumping in with the rest: it says the content
            # is intact and only the line endings moved, which is a different repair.
            results.append(Result(name, entry, LINE_ENDINGS, expected, actual))
        else:
            results.append(Result(name, entry, MISMATCH, expected, actual))
    return results


def verify_all(manifests: Iterable[str] = VERIFIED) -> list[Result]:
    results: list[Result] = []
    for relative in manifests:
        path = ROOT / relative
        if not path.is_file():
            raise FileNotFoundError(f"declared manifest is missing: {relative}")
        results.extend(verify(path))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--all",
        action="store_true",
        help="sweep every manifest in the repository, not only the declared ones",
    )
    args = parser.parse_args()

    if args.all:
        public_paths = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=ROOT, capture_output=True, check=True,
        ).stdout.decode("utf-8").split("\0")
        manifests = sorted(
            relative for relative in set(public_paths)
            if relative and "manifest" in Path(relative).name
            and relative.endswith(".json") and (ROOT / relative).is_file()
        )
    else:
        manifests = list(VERIFIED)

    results = verify_all(manifests)
    counts = {status: 0 for status in (OK, MISMATCH, LINE_ENDINGS, ABSENT)}
    for result in results:
        counts[result.status] += 1

    for result in results:
        if result.status == OK:
            continue
        print(f"[{result.status}] {result.manifest}")
        print(f"    {result.entry}")
        if result.status != ABSENT:
            print(f"    recorded {result.expected[:16]}...  actual {result.actual[:16]}...")

    print(
        f"\n{counts[OK]} ok, {counts[MISMATCH]} mismatched, "
        f"{counts[LINE_ENDINGS]} line-endings-only, {counts[ABSENT]} not in the repository"
    )
    failures = [r for r in results if r.failed]
    if failures:
        if any(r.status == ABSENT for r in failures):
            print(
                "\nA manifest names a missing repository file. Restore the file or "
                "correct the manifest entry."
            )
        if any(r.status in (MISMATCH, LINE_ENDINGS) for r in failures):
            print(
                "\nConfirm that the file changes are intended before updating their "
                "digests. After updating a manifest, check any manifest that references "
                "it by running this command with --all."
            )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
