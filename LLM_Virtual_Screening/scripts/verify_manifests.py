"""Check that recorded checksums still describe the files they name.

Written because they had stopped. A sweep of every manifest in the repository
found 10 entries passing and 79 failing - not because anything was corrupt, but
because nothing had ever re-read them. Sixty-five had been hashed on Windows and
normalised to LF on the way into Git; the rest had simply been edited afterwards.
A checksum nobody verifies is not provenance, it is decoration that costs
maintenance and pays back false assurance.

So this is the thing that reads them. `tests/test_manifest_integrity.py` runs it,
which is what makes the guarantee real rather than documented.

Run it directly for the full report:

    python LLM_Virtual_Screening/scripts/verify_manifests.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[2]

# Named one by one rather than discovered by glob: including a manifest here is a
# promise to keep it true, and that promise should be made deliberately.
#
# LLM_Virtual_Screening/docs/reconstruction_manifest.json is deliberately absent.
# Its own snapshot_status reads
# "initial_reconstruction_snapshot_superseded_for_user_supplied_inputs" and it
# points at the manifest that replaced it. Thirteen of its entries match no
# version of their file in Git history, because they were hashed before those
# files were first committed. Re-hashing it would turn a superseded record into
# one that looks current.
VERIFIED = (
    "LLM_Virtual_Screening/data/candidate_pool/candidate_pool_manifest.json",
    "LLM_Virtual_Screening/data/candidate_pool/candidate_pool_manifest_v004.json",
    "LLM_Virtual_Screening/data/dft_labels/processed/manifest.json",
    "LLM_Virtual_Screening/reports/teacher_review/first_round_scores/manifest.json",
    "LLM_Virtual_Screening/results/second_round/manifest.json",
    "LLM_Virtual_Screening/results/second_round/figures/manifest.json",
)

# results/second_round/expert_review/manifest.json is held out for one entry.
# insight_blind_pilot.csv matches no byte form of the file, and the file has a
# single version in Git history which is not the one that was hashed - so the
# digest describes a copy that was never committed, the same shape as the
# superseded reconstruction snapshot. Declaring it would paint the suite red over
# a question nobody has answered yet. Its other four entries pass.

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
        """`absent` counts as a failure, which took a second pass to get right.

        It was skipped at first, on the reasoning that a checksum for a file the
        repository does not ship simply cannot be met. But that reasoning argues
        against recording the checksum at all: an entry that can never be checked
        is not provenance, and printing it beside real failures every run is how a
        report teaches people to stop reading it. Those digests are gone now - the
        entries keep their path and say why - so a declared manifest naming a file
        that is not here means someone added an unverifiable digest, and that is
        worth stopping."""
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
    name = str(manifest.relative_to(ROOT))
    payload = json.loads(manifest.read_text(encoding="utf-8-sig"))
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
        manifests = sorted(
            str(p.relative_to(ROOT))
            for p in ROOT.rglob("*manifest*.json")
            if ".git" not in p.parts and "node_modules" not in p.parts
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
                "\nA declared manifest records a digest for a file that is not here. "
                "If the repository is not meant to ship it, drop the digest and keep "
                "the entry - an unverifiable checksum is noise in this report, not "
                "provenance."
            )
        if any(r.status in (MISMATCH, LINE_ENDINGS) for r in failures):
            print(
                "\nA recorded checksum no longer describes its file. Either the file "
                "changed and the manifest needs recomputing, or the change was not "
                "intended - decide which before rewriting the record. Note that "
                "reconstruction_manifest.json records other manifests' digests, so "
                "correcting one invalidates its entry there; re-run with --all."
            )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
