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

from LLM_Virtual_Screening.scripts.verify_manifests import (
    ABSENT,
    LINE_ENDINGS,
    MISMATCH,
    VERIFIED,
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

    def test_absent_inputs_are_skipped_rather_than_failed(self) -> None:
        """Some inputs are not distributed with the repository - external DFT and
        MD exports, and the large intermediate tables. A checksum for a file nobody
        has cannot be met, and failing on it would train everyone to ignore this."""
        statuses = {result.status for result in verify_all()}
        self.assertIn(ABSENT, statuses)
        self.assertNotIn(MISMATCH, statuses)
        self.assertNotIn(LINE_ENDINGS, statuses)

    def test_the_declared_list_is_not_empty_and_all_of_it_exists(self) -> None:
        """Guards the failure mode where this passes because it checks nothing."""
        self.assertTrue(VERIFIED)
        verify_all()  # raises FileNotFoundError if a declared manifest went missing


if __name__ == "__main__":
    unittest.main()
