"""
Download the literature corpus from Hugging Face.

**This script hits the network.** Per `docs/repository_conventions.md`, nothing
under `tests/` may do that; this is a CLI tool, so it lives in `scripts/` and
says so here.

The code is in git and the corpus is not. 7,084 documents and 24.5 GB of
publisher-licensed full text does not belong in a repository, and cannot be
redistributed, so it is published as the private Hugging Face dataset
`AI4QC/FLEX-Literature` and fetched on demand.

Two variants:

``slice``  ~60 documents, tens of MB. Chosen by set cover so that every
           publisher and file type, both record shapes, every electrolyte type
           and confidence level, the mining-error branch and the document-id
           quirk all appear at least once. It exists so a parser or an audit can
           be developed without the full download, and a random sample would not
           serve: the corpus is 58% Wiley and Elsevier, so a random fifty would
           carry no HTML and no error record at all. See `src/corpus_slice.py`.
``full``   all 7,084 documents, 24.5 GB.

    python Literature_Mining/molecule_extraction/scripts/fetch_corpus.py slice
    python Literature_Mining/molecule_extraction/scripts/fetch_corpus.py full --dest /Volumes/big/corpus

Resumable: `huggingface_hub` caches by content hash, so an interrupted download
continues instead of restarting. Access is private to AI4QC members; run
`huggingface-cli login` first.

`--workers` matters more than it looks for the full variant. A single connection
to the Hub runs at roughly 0.5 MB/s from here, so throughput is set by how many
run at once rather than by the link: 8 gives about 2.7 MB/s and a four-hour wait
for 24.5 GB, while 32 more than doubles it. The files are small and independent,
so there is nothing to serialize.

Too many is its own failure, though. At 32 workers this download died twice with
`ConnectError: nodename nor servname provided`, which is DNS resolution giving
out under the connection count rather than anything wrong with the network or
the credentials. 16 is the default for that reason.

A 14,170-file transfer will be interrupted, so retrying is built in rather than
left to whoever is watching. Each attempt skips what is already on disk, so a
retry costs a directory scan and resumes.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]

REPO_ID = "AI4QC/FLEX-Literature"
REPO_TYPE = "dataset"

DEFAULT_ROOT = PROJECT_ROOT / "Literature_Mining" / "molecule_extraction" / "data" / "corpus"

VARIANTS = {
    "slice": {
        "patterns": ["slice/*", "slice/**/*"],
        "default_dest": DEFAULT_ROOT / "slice",
        "approx_bytes": 120 << 20,
    },
    "full": {
        "patterns": ["fulltext/**/*", "processed/**/*", "manifest.csv", "README.md"],
        "default_dest": DEFAULT_ROOT / "full",
        "approx_bytes": 25 << 30,
    },
}


def free_bytes(path: Path) -> int:
    probe = path
    while not probe.exists():
        probe = probe.parent
    return shutil.disk_usage(probe).free


TRANSIENT = ("connect", "timeout", "temporarily", "nodename", "dns", "reset", "incomplete")


def is_transient(error: BaseException) -> bool:
    """Whether an error is worth retrying rather than reporting.

    A DNS failure part way through a 24 GB pull is not a permissions problem,
    and treating it as one sends whoever is watching to re-authenticate for no
    reason.
    """
    text = f"{type(error).__name__} {error}".lower()
    return any(marker in text for marker in TRANSIENT)


def fetch(variant: str, dest: Path, revision: str | None, workers: int = 16) -> Path:
    try:
        from huggingface_hub import snapshot_download
    except ImportError:  # pragma: no cover - dependency hint
        raise SystemExit(
            "huggingface_hub is required: pip install huggingface_hub"
        ) from None

    spec = VARIANTS[variant]
    dest.mkdir(parents=True, exist_ok=True)
    available = free_bytes(dest)
    if available < spec["approx_bytes"]:
        raise SystemExit(
            f"{variant} needs roughly {spec['approx_bytes'] >> 30} GiB and "
            f"{dest} has {available >> 30} GiB free. Point --dest at a larger "
            "volume, or fetch the slice instead."
        )

    print(f"fetching {variant} from {REPO_ID} -> {dest}", flush=True)
    return Path(
        snapshot_download(
            repo_id=REPO_ID,
            repo_type=REPO_TYPE,
            revision=revision,
            allow_patterns=spec["patterns"],
            local_dir=dest,
            max_workers=workers,
        )
    )


def fetch_with_retries(
    variant: str,
    dest: Path,
    revision: str | None,
    workers: int,
    attempts: int,
) -> Path:
    """Retry transient failures, backing off and easing up on concurrency.

    Halving the worker count on each retry addresses the likely cause: the
    failures seen here were DNS resolution collapsing under the connection
    count, not the link going away.
    """
    delay = 10
    for attempt in range(1, attempts + 1):
        try:
            return fetch(variant, dest, revision, workers)
        except Exception as error:  # noqa: BLE001 - the hub raises a wide range
            if attempt == attempts or not is_transient(error):
                raise
            workers = max(4, workers // 2)
            print(
                f"[WARN] attempt {attempt}/{attempts} hit "
                f"{type(error).__name__}; retrying in {delay}s with "
                f"{workers} workers. Completed files are skipped.",
                flush=True,
            )
            time.sleep(delay)
            delay = min(delay * 2, 120)
    raise RuntimeError("unreachable")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=sorted(VARIANTS), nargs="?", default="slice")
    parser.add_argument("--dest", type=Path, default=None)
    parser.add_argument(
        "--attempts",
        type=int,
        default=8,
        help="How many times to retry a transient failure before giving up.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=16,
        help="Concurrent downloads. Per-connection bandwidth is the limit here, "
        "not the link, so raising this raises throughput almost linearly.",
    )
    parser.add_argument(
        "--revision",
        default=None,
        help="Dataset revision to pin. Omit for the current head, which is right "
        "for exploring and wrong for anything reproducible.",
    )
    args = parser.parse_args()

    dest = args.dest or VARIANTS[args.variant]["default_dest"]
    try:
        path = fetch_with_retries(
            args.variant, dest, args.revision, args.workers, args.attempts
        )
    except Exception as error:  # noqa: BLE001 - the hub raises a wide range
        print(f"[FAIL] {type(error).__name__}: {error}")
        # Distinguish the two failures that look alike from the outside. A DNS
        # blip 60% into a 24 GB pull is not a permissions problem, and telling
        # someone to log in again sends them down the wrong path.
        if is_transient(error):
            print(
                "[INFO] this looks transient rather than a permissions problem. "
                "Re-run the same command; completed files are skipped, so it "
                "resumes where it stopped."
            )
        else:
            print(
                "[INFO] the dataset is private to AI4QC members; run "
                "`huggingface-cli login` with an account that has access."
            )
        return 1

    files = sorted(p for p in path.rglob("*") if p.is_file())
    total = sum(p.stat().st_size for p in files)
    print(f"[ OK ] {len(files)} files, {total / 1e6:.1f} MB under {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
