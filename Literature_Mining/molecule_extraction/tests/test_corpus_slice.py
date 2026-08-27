"""Offline tests for the corpus slice selection.

Per `docs/repository_conventions.md` nothing here touches the network, so the
inventory and the mined records are built as plain data. What is checked is the
part that would fail silently: a cover that quietly misses a rare publisher, or
a selection rule that admits 10 MB PDFs and turns a slice meant to be pulled in
seconds into 300 MB.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from Literature_Mining.molecule_extraction.src.corpus_slice import (  # noqa: E402
    InventoryEntry,
    RecordFeatures,
    choose,
    coverage_targets,
    format_representatives,
    read_inventory,
    read_records,
    summarize,
)


def entry(doc_id, publisher, file_type, size):
    return InventoryEntry(
        doc_id=doc_id,
        relative_path=f"fulltext/{publisher}/{doc_id}.{file_type}",
        file_type=file_type,
        size_bytes=size,
    )


def feature(doc_id, **kwargs):
    base = dict(
        doc_id=doc_id,
        is_relevant=True,
        n_insights=2,
        n_targets=2,
        electrolyte_type="mixed",
        application="battery",
        confidence="high",
        has_error=False,
        id_kept_slash=False,
    )
    return RecordFeatures(**{**base, **kwargs})


@pytest.fixture
def corpus():
    """A miniature corpus with the same shape problem as the real one.

    Wiley dominates, and there is exactly one HTML document and one error
    record, which is what a random sample would drop.
    """
    inventory = {f"w{i}": entry(f"w{i}", "wiley", "pdf", 5_000_000) for i in range(20)}
    inventory["e1"] = entry("e1", "elsevier", "xml", 400_000)
    inventory["h1"] = entry("h1", "other", "html", 50_000)
    inventory["a1"] = entry("a1", "aaas", "pdf", 900_000)
    records = {d: feature(d) for d in inventory}
    records["h1"] = feature("h1", electrolyte_type="sodium")
    records["a1"] = feature("a1", has_error=True, is_relevant=False, n_insights=0)
    records["e1"] = feature("e1", id_kept_slash=True, n_insights=9)
    return inventory, records


class TestCoverageTargets:
    def test_every_publisher_and_type_pair_is_a_target(self, corpus):
        inventory, records = corpus
        targets = coverage_targets(inventory, records)
        assert "publisher_type:wiley/pdf" in targets
        assert "publisher_type:other/html" in targets
        assert "publisher_type:aaas/pdf" in targets

    def test_rare_paths_are_targets(self, corpus):
        inventory, records = corpus
        targets = coverage_targets(inventory, records)
        assert targets["record:error"] == {"a1"}
        assert targets["doc_id:kept_slash"] == {"e1"}
        assert targets["electrolyte_type:sodium"] == {"h1"}

    def test_a_document_outside_the_mined_corpus_is_its_own_target(self):
        inventory = {"x1": entry("x1", "rsc", "pdf", 1000)}
        targets = coverage_targets(inventory, {})
        assert targets["record:absent"] == {"x1"}


class TestChoose:
    def test_the_cover_is_complete(self, corpus):
        inventory, records = corpus
        report = choose(inventory, records, limit=10)
        assert report.coverage_fraction == 1.0
        assert report.uncovered == ()

    def test_the_rare_documents_a_random_sample_would_miss_are_all_in(self, corpus):
        """The whole reason this is a cover and not a sample."""
        inventory, records = corpus
        report = choose(inventory, records, limit=8)
        for rare in ("h1", "a1", "e1"):
            assert rare in report.doc_ids, rare

    def test_required_documents_are_pinned_regardless_of_coverage(self, corpus):
        inventory, records = corpus
        report = choose(inventory, records, limit=6, required=("w7",))
        assert "w7" in report.doc_ids
        assert "required" in report.reason_for["w7"]

    def test_every_covered_document_records_why(self, corpus):
        inventory, records = corpus
        report = choose(inventory, records, limit=6)
        for doc_id in report.doc_ids:
            if doc_id in report.filler:
                continue
            assert report.reason_for[doc_id], doc_id

    def test_ties_break_toward_the_smaller_file(self):
        """Two interchangeable documents differ only in download time.

        Same publisher, same file type, same size bucket, so they cover exactly
        the same targets. Breaking the tie toward more extracted statements
        instead is what made an earlier cover 148 MB on its own.
        """
        inventory = {
            "big": entry("big", "rsc", "pdf", 3_000_000),
            "small": entry("small", "rsc", "pdf", 2_500_000),
        }
        records = {
            "big": feature("big", n_insights=40),
            "small": feature("small", n_insights=1),
        }
        report = choose(inventory, records, limit=1)
        assert report.doc_ids == ("small",)

    def test_size_buckets_are_covered_even_when_that_costs_bytes(self):
        """The extremes are deliberate targets: timeout paths only show up there.

        So a large file is admitted when it is the only owner of its bucket, and
        that is not the tie-break rule failing.
        """
        inventory = {
            "huge": entry("huge", "rsc", "pdf", 9_000_000),
            "tiny": entry("tiny", "rsc", "pdf", 50_000),
        }
        records = {d: feature(d) for d in inventory}
        report = choose(inventory, records, limit=2)
        assert set(report.doc_ids) == {"huge", "tiny"}

    def test_the_limit_is_respected(self, corpus):
        inventory, records = corpus
        report = choose(inventory, records, limit=5)
        assert len(report.doc_ids) == 5


class TestFormatRepresentatives:
    def test_one_original_per_publisher_and_type(self, corpus):
        inventory, records = corpus
        report = choose(inventory, records, limit=len(inventory))
        pairs = {
            (inventory[d].publisher, inventory[d].file_type)
            for d in report.fulltext_for
        }
        assert len(pairs) == len(report.fulltext_for)

    def test_the_smallest_of_each_pair_is_chosen(self):
        inventory = {
            "big": entry("big", "wiley", "pdf", 9_000_000),
            "small": entry("small", "wiley", "pdf", 100_000),
        }
        assert format_representatives(["big", "small"], inventory) == ("small",)

    def test_originals_are_a_subset_of_the_slice(self, corpus):
        inventory, records = corpus
        report = choose(inventory, records, limit=10)
        assert set(report.fulltext_for) <= set(report.doc_ids)


class TestSummary:
    def test_the_estimate_separates_originals_from_parsed(self, corpus):
        inventory, records = corpus
        report = choose(inventory, records, limit=8)
        manifest = summarize(report, inventory, records)
        assert manifest["n_with_original"] == len(report.fulltext_for)
        assert manifest["total_bytes"] == (
            manifest["fulltext_bytes"] + manifest["processed_bytes_estimate"]
        )

    def test_the_summary_says_it_is_not_a_random_sample(self, corpus):
        inventory, records = corpus
        manifest = summarize(choose(inventory, records, limit=8), inventory, records)
        assert "Not a random sample" in manifest["selection"]

    def test_every_document_reports_what_it_was_kept_for(self, corpus):
        inventory, records = corpus
        manifest = summarize(choose(inventory, records, limit=8), inventory, records)
        assert all(d["kept_for"] for d in manifest["documents"])


class TestReaders:
    def test_inventory_ignores_processed_rows(self, tmp_path):
        path = tmp_path / "manifest.csv"
        path.write_text(
            "relative_path,file_type,size_bytes,sha256\n"
            "fulltext/wiley/10.1_a.pdf,pdf,100,x\n"
            "processed/wiley/10.1_a.json,processed,10,y\n",
            encoding="utf-8",
        )
        inventory = read_inventory(path)
        assert set(inventory) == {"10.1_a"}
        assert inventory["10.1_a"].publisher == "wiley"

    def test_records_are_keyed_by_the_normalized_id_and_flag_the_slash(self, tmp_path):
        """A record that kept the DOI slash breaks a naive filename lookup."""
        path = tmp_path / "records.jsonl"
        path.write_text(
            json.dumps(
                {"doc_id": "10.1016/j.x.2020.1", "is_electrolyte_relevant": True}
            )
            + "\n",
            encoding="utf-8",
        )
        records = read_records(path)
        assert "10.1016_j.x.2020.1" in records
        assert records["10.1016_j.x.2020.1"].id_kept_slash is True
