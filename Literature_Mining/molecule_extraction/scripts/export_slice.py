"""
Build the `slice` variant of the literature corpus and publish it.

**This script hits the network and needs write access** to the Hugging Face
dataset. Per `docs/repository_conventions.md` that keeps it out of `tests/`; it
is a standalone CLI, so it lives here and says so.

The slice exists so a parser change or an extraction audit can be developed
without pulling 24.5 GB. What goes in it is decided by
`src/corpus_slice.py`, by set cover rather than by sampling, because the corpus
is 58% Wiley and Elsevier and a random fifty documents would carry no HTML, no
`aaas`, and no mining-error record. Those are the code paths that break.

Three steps, and `--dry-run` stops after the first:

1. choose document ids from the dataset inventory plus the mined records, with
   no network beyond the 1.8 MB `manifest.csv`;
2. download the chosen fulltext and processed pairs;
3. upload them under `slice/`, with `slice/SLICE.json` recording what was chosen
   and what each document was kept for.

    python Literature_Mining/molecule_extraction/scripts/export_slice.py --dry-run
    python Literature_Mining/molecule_extraction/scripts/export_slice.py --limit 60 --publish
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from Literature_Mining.molecule_extraction.src.corpus_slice import (  # noqa: E402
    DEFAULT_LIMIT,
    DEFAULT_MAX_BYTES,
    choose,
    read_inventory,
    read_records,
    summarize,
)

REPO_ID = "AI4QC/FLEX-Literature"
REPO_TYPE = "dataset"

RECORDS = (
    PROJECT_ROOT
    / "Literature_Mining"
    / "insight_mining"
    / "results"
    / "electrolyte"
    / "processed"
    / "electrolyte_insight_records_cleaned.jsonl"
)
STAGING = (
    PROJECT_ROOT / "Literature_Mining" / "molecule_extraction" / "data" / "corpus" / "staging"
)

# Documents pinned into the slice whatever they cover. A consumer's error path
# needs the input that triggers it, and these are the two known-awkward records:
# a DOI whose prefix is wrong in the mined corpus, and the largest single PDF.
REQUIRED_DOC_IDS = ("10.1039_s41467-020-15544-x",)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    parser.add_argument(
        "--max-bytes",
        type=int,
        default=DEFAULT_MAX_BYTES,
        help="Byte budget for the density filler. The cover ignores it.",
    )
    parser.add_argument("--records", type=Path, default=RECORDS)
    parser.add_argument("--staging", type=Path, default=STAGING)
    parser.add_argument("--revision", default=None)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Choose and report, download nothing.",
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Upload the staged slice. Off by default: this writes to a shared dataset.",
    )
    args = parser.parse_args()

    try:
        from huggingface_hub import HfApi, hf_hub_download
    except ImportError:  # pragma: no cover
        raise SystemExit("huggingface_hub is required: pip install huggingface_hub")

    api = HfApi()
    revision = args.revision or api.dataset_info(REPO_ID).sha
    inventory_path = Path(
        hf_hub_download(REPO_ID, "manifest.csv", repo_type=REPO_TYPE, revision=revision)
    )
    inventory = read_inventory(inventory_path)

    if not args.records.exists():
        print(f"[FAIL] mined records not found at {args.records}")
        return 1
    records = read_records(args.records)

    report = choose(
        inventory,
        records,
        limit=args.limit,
        max_bytes=args.max_bytes,
        required=REQUIRED_DOC_IDS,
    )
    manifest = summarize(report, inventory, records)
    manifest["source"] = {"repo_id": REPO_ID, "revision": revision}

    print(f"{REPO_ID} @ {revision[:12]}")
    print(f"  inventory: {len(inventory)} documents   records: {len(records)}")
    print(f"  chose {manifest['n_documents']} documents"
          f"  ({manifest['chosen_by_cover']} by cover,"
          f" {manifest['chosen_as_filler']} as density filler)")
    print(f"  coverage: {report.targets_covered}/{report.targets_total} targets"
          f" = {report.coverage_fraction * 100:.1f}%")
    if report.uncovered:
        print(f"  uncovered: {list(report.uncovered)}")
    print(f"  size: ~{manifest['total_bytes'] / 1e6:.1f} MB"
          f"  ({manifest['n_with_original']} originals"
          f" {manifest['fulltext_bytes'] / 1e6:.1f} MB"
          f" + {manifest['n_documents']} parsed"
          f" ~{manifest['processed_bytes_estimate'] / 1e6:.1f} MB)")
    print(f"  publishers: {manifest['by_publisher']}")
    print(f"  file types: {manifest['by_file_type']}")
    print(f"  extracted statements in the slice: "
          f"{manifest['insights_per_document']['total']}")

    if args.dry_run:
        print("[INFO] --dry-run: nothing downloaded, nothing published.")
        return 0

    staging: Path = args.staging
    if staging.exists():
        shutil.rmtree(staging)
    (staging / "slice").mkdir(parents=True, exist_ok=True)

    originals = set(report.fulltext_for)
    for doc_id in report.doc_ids:
        entry = inventory.get(doc_id)
        if entry is None:
            continue
        wanted = [
            entry.relative_path.replace("fulltext/", "processed/", 1).rsplit(".", 1)[0]
            + ".json"
        ]
        # The original only for the format representatives; see src/corpus_slice.py
        # on why carrying all of them cost 148 MB and bought nothing.
        if doc_id in originals:
            wanted.append(entry.relative_path)
        for relative in wanted:
            try:
                source = Path(
                    hf_hub_download(
                        REPO_ID, relative, repo_type=REPO_TYPE, revision=revision
                    )
                )
            except Exception as error:  # noqa: BLE001
                print(f"[WARN] {relative}: {type(error).__name__}")
                continue
            target = staging / "slice" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)

    (staging / "slice" / "SLICE.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    staged = sorted(p for p in (staging / "slice").rglob("*") if p.is_file())
    print(f"[ OK ] staged {len(staged)} files, "
          f"{sum(p.stat().st_size for p in staged) / 1e6:.1f} MB under {staging}")

    if not args.publish:
        print("[INFO] not published. Re-run with --publish to upload to "
              f"{REPO_ID} under slice/.")
        return 0

    api.upload_folder(
        folder_path=str(staging / "slice"),
        path_in_repo="slice",
        repo_id=REPO_ID,
        repo_type=REPO_TYPE,
        commit_message=(
            f"data: publish a {manifest['n_documents']}-document slice "
            f"covering {report.targets_covered}/{report.targets_total} paths"
        ),
    )
    print(f"[ OK ] published slice/ to {REPO_ID}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
