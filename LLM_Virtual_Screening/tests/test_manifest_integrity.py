"""Regression tests for the published file checksums."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import Mock, patch

from LLM_Virtual_Screening.scripts.verify_manifests import (
    ABSENT,
    LINE_ENDINGS,
    MISMATCH,
    OK,
    PAPER_SOURCE_DATA_MANIFEST,
    VERIFIED,
    _as_crlf,
    _digest,
    _verification_bytes,
    verify,
    verify_all,
)


class ManifestIntegrityTests(unittest.TestCase):
    def test_every_declared_checksum_still_describes_its_file(self) -> None:
        failures = [result for result in verify_all() if result.failed]
        self.assertEqual(
            [],
            failures,
            "\n".join(
                f"{r.manifest} :: {r.entry} :: {r.status} "
                f"(recorded {r.expected[:16]}, actual {r.actual[:16]})"
                for r in failures
            ),
        )

    def test_line_ending_drift_is_reported_as_its_own_kind(self) -> None:
        body = b"line one\nline two\n"
        self.assertNotEqual(_digest(body), _digest(_as_crlf(body)))
        self.assertEqual(_as_crlf(_as_crlf(body)), _as_crlf(body))

    def test_no_declared_checksum_names_a_file_the_repository_lacks(self) -> None:
        statuses = {result.status for result in verify_all()}
        self.assertNotIn(ABSENT, statuses)
        self.assertNotIn(MISMATCH, statuses)
        self.assertNotIn(LINE_ENDINGS, statuses)

    def test_the_declared_list_is_not_empty_and_all_of_it_exists(self) -> None:
        """Guards the failure mode where this passes because it checks nothing."""
        self.assertTrue(VERIFIED)
        verify_all()  # raises FileNotFoundError if a declared manifest went missing

    def test_source_data_manifest_checks_local_exports_separately(self) -> None:
        local_bytes = b"export value\n"
        payload = {
            "exports": [{"path": "export.csv", "sha256": _digest(local_bytes)}],
            "external_exports": [
                {
                    "path": "trace.csv.gz",
                    "sha256": _digest(b"trace bytes"),
                    "distribution": "huggingface",
                    "asset_manifest": "data/experimental/hf_manifest.csv",
                },
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / PAPER_SOURCE_DATA_MANIFEST
            manifest.parent.mkdir(parents=True)
            manifest.write_text(json.dumps(payload), encoding="utf-8")
            (manifest.parent / "export.csv").write_bytes(local_bytes)
            ordinary_manifest = manifest.with_name("ordinary_manifest.json")
            ordinary_manifest.write_text(json.dumps(payload), encoding="utf-8")
            with (
                patch("LLM_Virtual_Screening.scripts.verify_manifests.ROOT", root),
                patch("LLM_Virtual_Screening.scripts.verify_manifests._verification_bytes", Path.read_bytes),
            ):
                self.assertEqual(
                    [("export.csv", OK)], [(result.entry, result.status) for result in verify(manifest)]
                )
                self.assertEqual([OK, ABSENT], [result.status for result in verify(ordinary_manifest)])

    def test_real_worktree_edit_is_not_hidden_by_git_canonical_bytes(self) -> None:
        path = Mock()
        path.relative_to.return_value = Path("tracked.csv")
        path.read_bytes.return_value = b"changed worktree bytes"
        with patch(
            "LLM_Virtual_Screening.scripts.verify_manifests.subprocess.run",
            return_value=CompletedProcess([], 1),
        ):
            self.assertEqual(_verification_bytes(path), b"changed worktree bytes")


if __name__ == "__main__":
    unittest.main()
