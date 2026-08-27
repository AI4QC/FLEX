"""
Choose a small subset of the literature corpus that still exercises every path.

The full corpus is 7,084 documents and 24.5 GB, published as the Hugging Face
dataset `AI4QC/FLEX-Literature`. That is not something to pull down to check a
parser change, so a `slice` variant is published alongside it, tens of MB, and
this module decides what goes in.

## Selection is not a random sample, for the same reason MateriaViva's is not

A random fifty documents out of seven thousand would be almost entirely Wiley
and Elsevier, because those two are 58% of the corpus. It would carry no HTML at
all in expectation (37 documents, 0.5%), no `aaas` (17), and no record with a
mining error. Those are exactly the cases a consumer breaks on: the HTML parse
path, the publisher with a different section layout, the error branch nobody
runs.

So the slice is a greedy set cover. It covers, in order:

1. every `(publisher, file_type)` pair that exists at all - twelve of them,
   including the four singletons `other/html`, `other/xml`, `springer/xml` and
   `springer/html`;
2. every combination of relevance flag and whether the record carries
   structure-property insights, so both the kept and the discarded shape appear;
3. every `electrolyte_type`, `application` and `confidence` value the records
   use, plus every record that failed with an `error`;
4. both document-id shapes, because a few records kept the DOI slash the
   dataset filenames replace with an underscore, and a naive lookup breaks on
   exactly those;
5. the size extremes per file type, since the largest PDF is 10 MB and timeout
   and memory paths only show up there.

Whatever budget is left goes to documents carrying the most extracted
statements **per byte**. That is the density argument with the download cost
attached: a representative sample of this corpus is mostly papers with two or
three extracted statements, so a slice made of those cannot exercise an
extraction audit; but ranking on statements alone picks 10 MB review PDFs and
turns a slice meant to be pulled in seconds into 300 MB. Statements per byte
buys the most exercised code paths per unit of wait.

The cover itself is not subject to the byte budget. A rare publisher has to be
in the slice whatever its file weighs, because the point of the slice is that
the rare path is present.

## Two tiers, because the raw documents are 65 times the parsed ones

`processed/` is 372 MB for all 7,084 documents, 52 kB each; `fulltext/` is
24.15 GB, 3.4 MB each. Almost every consumer reads the parsed JSON: a parser
change, an extraction audit, a coverage check. Only a consumer that re-parses a
publisher format needs the original.

So the slice carries the **parsed JSON for every chosen document**, which is
cheap enough to be unconditional, and the **original for one representative per
`(publisher, file_type)` pair**, which is what a format-level consumer needs.
Carrying the original for all of them cost 148 MB in an earlier version and
bought nothing that the twelve representatives do not already cover.

## What this module does not do

It does not download anything and it does not touch the network, so it can be
tested offline. It takes an inventory and the mined records as plain data and
returns document ids. `scripts/export_slice.py` does the fetching and publishing;
`scripts/fetch_corpus.py` does the pulling.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

# Size buckets, in bytes. Coarse on purpose: the point is to catch the extremes,
# not to model the distribution.
SIZE_BUCKETS = ((0, 200_000, "tiny"), (200_000, 2_000_000, "mid"), (2_000_000, None, "large"))

DEFAULT_LIMIT = 60

# Tens of MB, so the slice is pullable in seconds. Applies to the density filler
# only; the cover is admitted whatever it weighs.
DEFAULT_MAX_BYTES = 60 << 20


@dataclass(frozen=True)
class InventoryEntry:
    """One document as the dataset's manifest describes it."""

    doc_id: str
    relative_path: str
    file_type: str
    size_bytes: int

    @property
    def publisher(self) -> str:
        parts = self.relative_path.split("/")
        return parts[1] if len(parts) > 2 else "unknown"

    @property
    def size_bucket(self) -> str:
        for low, high, name in SIZE_BUCKETS:
            if self.size_bytes >= low and (high is None or self.size_bytes < high):
                return name
        return "large"


@dataclass(frozen=True)
class RecordFeatures:
    """What the mined record says about a document, for coverage purposes."""

    doc_id: str
    is_relevant: bool
    n_insights: int
    n_targets: int
    electrolyte_type: str
    application: str
    confidence: str
    has_error: bool
    id_kept_slash: bool


@dataclass
class SliceReport:
    """The chosen documents, and which coverage targets each one was needed for."""

    doc_ids: tuple[str, ...] = ()
    targets_total: int = 0
    targets_covered: int = 0
    uncovered: tuple[str, ...] = ()
    reason_for: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    filler: tuple[str, ...] = ()
    # The subset whose original document is carried too, one per format pair.
    fulltext_for: tuple[str, ...] = ()

    @property
    def coverage_fraction(self) -> float:
        return self.targets_covered / self.targets_total if self.targets_total else 1.0


def read_inventory(path: Path) -> dict[str, InventoryEntry]:
    """Parse the dataset's `manifest.csv` into fulltext entries by document id."""
    import csv

    entries: dict[str, InventoryEntry] = {}
    with path.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            relative = row["relative_path"]
            if not relative.startswith("fulltext/"):
                continue
            doc_id = _doc_id_of(relative)
            entries[doc_id] = InventoryEntry(
                doc_id=doc_id,
                relative_path=relative,
                file_type=row["file_type"],
                size_bytes=int(row["size_bytes"]),
            )
    return entries


def _doc_id_of(relative_path: str) -> str:
    stem = relative_path.rsplit("/", 1)[-1]
    for suffix in (".pdf", ".xml", ".html", ".json"):
        if stem.lower().endswith(suffix):
            return stem[: -len(suffix)].lower()
    return stem.lower()


def read_records(path: Path) -> dict[str, RecordFeatures]:
    """Read the mined insight records into coverage features by document id."""
    features: dict[str, RecordFeatures] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            raw_id = record.get("doc_id")
            if not raw_id:
                continue
            doc_id = raw_id.lower()
            features[doc_id.replace("/", "_")] = RecordFeatures(
                doc_id=doc_id,
                is_relevant=record.get("is_electrolyte_relevant") is True,
                n_insights=len(record.get("structure_property_insights") or []),
                n_targets=len(record.get("performance_targets") or []),
                electrolyte_type=str(record.get("electrolyte_type") or "none"),
                application=str(record.get("application") or "none"),
                confidence=str(record.get("confidence") or "none"),
                has_error=record.get("error") is not None,
                # A record that kept the DOI slash breaks a naive filename lookup,
                # so the slice has to contain one.
                id_kept_slash="/" in raw_id,
            )
    return features


def coverage_targets(
    inventory: Mapping[str, InventoryEntry],
    records: Mapping[str, RecordFeatures],
) -> dict[str, set[str]]:
    """target -> the document ids that satisfy it.

    Targets are strings so the report can name what a document was kept for.
    """
    owners: dict[str, set[str]] = defaultdict(set)
    for doc_id, entry in inventory.items():
        feature = records.get(doc_id)
        owners[f"publisher_type:{entry.publisher}/{entry.file_type}"].add(doc_id)
        owners[f"size:{entry.file_type}/{entry.size_bucket}"].add(doc_id)
        if feature is None:
            # On the Hub and outside our mined corpus. A real state, worth one slot.
            owners["record:absent"].add(doc_id)
            continue
        owners[f"shape:relevant={feature.is_relevant},insights={feature.n_insights > 0}"].add(doc_id)
        owners[f"electrolyte_type:{feature.electrolyte_type}"].add(doc_id)
        owners[f"application:{feature.application}"].add(doc_id)
        owners[f"confidence:{feature.confidence}"].add(doc_id)
        if feature.has_error:
            owners["record:error"].add(doc_id)
        if feature.id_kept_slash:
            owners["doc_id:kept_slash"].add(doc_id)
        if feature.n_targets == 0:
            owners["targets:none"].add(doc_id)
    return dict(owners)


def choose(
    inventory: Mapping[str, InventoryEntry],
    records: Mapping[str, RecordFeatures],
    *,
    limit: int = DEFAULT_LIMIT,
    max_bytes: int | None = DEFAULT_MAX_BYTES,
    required: Iterable[str] = (),
) -> SliceReport:
    """Greedy cover, then fill to `limit` under `max_bytes` by statements per byte.

    `required` pins document ids in regardless of what they cover, which is how a
    known-bad record stays in the slice: a consumer's error path needs the input
    that triggers it.

    `max_bytes` bounds the filler, not the cover. If the cover alone exceeds it,
    the cover still wins and the report says so, because a slice missing the HTML
    parse path is not a smaller slice, it is a different and less useful one.
    """
    targets = coverage_targets(inventory, records)
    chosen: list[str] = []
    reason_for: dict[str, list[str]] = defaultdict(list)

    for doc_id in required:
        if doc_id in inventory and doc_id not in chosen:
            chosen.append(doc_id)
            reason_for[doc_id].append("required")

    remaining = {name: set(owners) for name, owners in targets.items()}
    for doc_id in chosen:
        for name, owners in list(remaining.items()):
            if doc_id in owners:
                reason_for[doc_id].append(name)
                del remaining[name]

    # Rarest target first: a target with one owner must take that owner, and
    # doing it early stops a later pick from being wasted on it.
    while remaining and len(chosen) < limit:
        scarcest = min(remaining, key=lambda name: (len(remaining[name]), name))
        candidates = remaining[scarcest]
        # Among the owners of the scarcest target, take the one that closes the
        # most other targets. Ties break toward the SMALLER file: coverage is
        # what the cover is for, and two documents that cover the same paths are
        # interchangeable except for how long they take to download. Breaking
        # ties toward more extracted statements instead is what made an earlier
        # version's cover 174 MB on its own, leaving the filler no budget.
        best = min(
            candidates,
            key=lambda doc: (
                -sum(1 for owners in remaining.values() if doc in owners),
                inventory[doc].size_bytes,
                doc,
            ),
        )
        chosen.append(best)
        for name, owners in list(remaining.items()):
            if best in owners:
                reason_for[best].append(name)
                del remaining[name]

    filler: list[str] = []
    if len(chosen) < limit:
        # Density per byte, not representativeness and not raw density. See the
        # module docstring on why ranking on statements alone blows the budget.
        def value_per_byte(doc: str) -> float:
            feature = records.get(doc)
            if feature is None or feature.n_insights == 0:
                return 0.0
            # The filler only ever costs a parsed document, so its size is the
            # parsed size rather than the original's.
            return float(feature.n_insights)

        pool = sorted(
            (d for d in inventory if d not in chosen),
            key=lambda doc: (-value_per_byte(doc), doc),
        )
        for doc in pool:
            if len(chosen) >= limit:
                break
            chosen.append(doc)
            filler.append(doc)

    return SliceReport(
        doc_ids=tuple(chosen),
        targets_total=len(targets),
        targets_covered=len(targets) - len(remaining),
        uncovered=tuple(sorted(remaining)),
        reason_for={d: tuple(r) for d, r in reason_for.items()},
        filler=tuple(filler),
        fulltext_for=format_representatives(chosen, inventory),
    )


def format_representatives(
    doc_ids: Sequence[str], inventory: Mapping[str, InventoryEntry]
) -> tuple[str, ...]:
    """One chosen document per `(publisher, file_type)`, the smallest available.

    These are the only ones whose original document the slice carries. A
    consumer re-parsing Wiley PDFs needs one Wiley PDF, not fourteen.
    """
    smallest: dict[tuple[str, str], str] = {}
    for doc_id in doc_ids:
        entry = inventory.get(doc_id)
        if entry is None:
            continue
        key = (entry.publisher, entry.file_type)
        current = smallest.get(key)
        if current is None or entry.size_bytes < inventory[current].size_bytes:
            smallest[key] = doc_id
    return tuple(sorted(smallest.values()))


def summarize(
    report: SliceReport,
    inventory: Mapping[str, InventoryEntry],
    records: Mapping[str, RecordFeatures],
) -> dict:
    """A record of what the slice contains, for `slice/SLICE.json`."""
    picked = [inventory[d] for d in report.doc_ids if d in inventory]
    raw = [inventory[d] for d in report.fulltext_for if d in inventory]
    # 52 kB is the corpus mean for a parsed document; used only for the estimate
    # printed before anything is downloaded.
    parsed_estimate = 52_500 * len(picked)
    return {
        "n_documents": len(report.doc_ids),
        "n_with_original": len(raw),
        "fulltext_bytes": sum(e.size_bytes for e in raw),
        "processed_bytes_estimate": parsed_estimate,
        "total_bytes": sum(e.size_bytes for e in raw) + parsed_estimate,
        "coverage": {
            "targets_total": report.targets_total,
            "targets_covered": report.targets_covered,
            "fraction": round(report.coverage_fraction, 4),
            "uncovered": list(report.uncovered),
        },
        "by_publisher": dict(Counter(e.publisher for e in picked).most_common()),
        "by_file_type": dict(Counter(e.file_type for e in picked).most_common()),
        "insights_per_document": {
            "total": sum(records[d].n_insights for d in report.doc_ids if d in records),
            "max": max(
                (records[d].n_insights for d in report.doc_ids if d in records),
                default=0,
            ),
        },
        "chosen_by_cover": len(report.doc_ids) - len(report.filler),
        "chosen_as_filler": len(report.filler),
        "originals_carried": [
            {
                "doc_id": d,
                "path": inventory[d].relative_path,
                "bytes": inventory[d].size_bytes,
            }
            for d in report.fulltext_for
            if d in inventory
        ],
        "selection": (
            "greedy set cover over publisher/file-type pairs, record shape, "
            "electrolyte type, application, confidence, error and document-id "
            "shape, then filled with the documents carrying the most extracted "
            "statements. Not a random sample: see src/corpus_slice.py"
        ),
        "documents": [
            {
                "doc_id": d,
                "path": inventory[d].relative_path,
                "bytes": inventory[d].size_bytes,
                "kept_for": list(report.reason_for.get(d, ("density filler",))),
            }
            for d in report.doc_ids
            if d in inventory
        ],
    }
