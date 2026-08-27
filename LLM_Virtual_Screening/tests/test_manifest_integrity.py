"""The check that makes the recorded checksums mean something.

Before this existed, a sweep of every manifest found 10 entries passing and 79
failing. Nothing was corrupt - nothing had ever re-read them, so drift accumulated
silently for as long as the repository had existed. A checksum nobody verifies is
decoration: it costs maintenance and pays back false assurance.

If this test fails, a recorded checksum has stopped describing its file. That is
a question before it is a fix: either the file changed on purpose and the manifest
needs recomputing, or it changed by accident and the manifest is the alarm.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import Mock, patch

from LLM_Virtual_Screening.scripts.verify_manifests import (
    ABSENT,
    LINE_ENDINGS,
    MISMATCH,
    VERIFIED,
    _verification_bytes,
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
        """Hashing on Windows and committing as LF accounted for 65 of the 79
        failures. Naming it separately is what turned that from seventy-nine
        unexplained defects into one explained cause."""
        from LLM_Virtual_Screening.scripts.verify_manifests import _as_crlf, _digest

        body = b"line one\nline two\n"
        self.assertNotEqual(_digest(body), _digest(_as_crlf(body)))
        self.assertEqual(_as_crlf(_as_crlf(body)), _as_crlf(body))

    def test_no_declared_checksum_names_a_file_the_repository_lacks(self) -> None:
        """Every recorded digest must be checkable by anyone who clones.

        Six entries used to name external exports and large intermediate tables
        that are not distributed here. They were skipped rather than failed, which
        put six permanent lines in a report whose whole value is that a line in it
        means something. The digests were dropped instead - the entries keep their
        path and say why - so anything left that cannot be found is a mistake."""
        statuses = {result.status for result in verify_all()}
        self.assertNotIn(ABSENT, statuses)
        self.assertNotIn(MISMATCH, statuses)
        self.assertNotIn(LINE_ENDINGS, statuses)

    def test_the_declared_list_is_not_empty_and_all_of_it_exists(self) -> None:
        """Guards the failure mode where this passes because it checks nothing."""
        self.assertTrue(VERIFIED)
        verify_all()  # raises FileNotFoundError if a declared manifest went missing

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
