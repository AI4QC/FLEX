from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from LLM_Virtual_Screening.scripts.build_second_round_review_packets import (
    INSIGHT_SCORES,
    MOLECULE_SCORES,
    stable_order,
)


CAS_PATTERN = re.compile(r"^[1-9][0-9]{1,6}-[0-9]{2}-[0-9]$")


def valid_cas(value: str) -> bool:
    if not CAS_PATTERN.fullmatch(value):
        return False
    digits = value.replace("-", "")
    checksum = sum(
        int(digit) * weight
        for weight, digit in enumerate(reversed(digits[:-1]), 1)
    )
    return checksum % 10 == int(digits[-1])


class SecondRoundReviewPacketTests(unittest.TestCase):
    def test_stable_order_is_repeatable(self) -> None:
        values = {"A", "B", "C", "D"}
        first = stable_order(values, 20260826, "gpt")
        self.assertEqual(first, stable_order(values, 20260826, "gpt"))
        self.assertEqual(set(first), values)

    def test_review_html_keeps_molecule_and_insight_guidance_separate(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "review.html"
            subprocess.run(
                [sys.executable, "-m",
                 "LLM_Virtual_Screening.scripts.build_second_round_review_html",
                 "--output", str(output)],
                cwd=Path(__file__).resolve().parents[2],
                check=True,
                capture_output=True,
            )
            html = output.read_text(encoding="utf-8")
        self.assertIn('<html lang="en">', html)
        self.assertNotRegex(html, r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]")
        self.assertIn('id="moleculeRubric"', html)
        self.assertIn('id="insightRubric"', html)
        self.assertIn("Score the molecule itself", html)
        self.assertIn("Score the quality of each written explanation", html)
        self.assertIn("EC/DMC/EMC Reference Solvents", html)
        self.assertIn('id="referenceRows"', html)
        review_data = html.split('id="reviewData" type="application/json">', 1)[1]
        payload = json.loads(review_data.split("</script>", 1)[0])
        self.assertEqual(len(payload["molecules"]), 74)
        self.assertEqual(len(payload["insights"]), 40)

    def test_public_review_tables_are_blank_and_hide_provenance(self) -> None:
        review_dir = (
            Path(__file__).resolve().parents[1]
            / "results/second_round/expert_review"
        )
        hidden = {
            "candidate_id", "analysis_id", "model", "prompt", "model_support",
            "supporting_models", "source_selection_sha256",
        }
        for filename, score_fields in (
            ("p4_molecule_review.csv", MOLECULE_SCORES),
            ("insight_blind_pilot.csv", INSIGHT_SCORES),
        ):
            with (review_dir / filename).open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertTrue(rows)
            self.assertTrue(hidden.isdisjoint(rows[0]))
            self.assertTrue(all(not row[field] for row in rows for field in score_fields))

    def test_molecule_review_has_first_round_identity_and_descriptor_context(self) -> None:
        path = (
            Path(__file__).resolve().parents[1]
            / "results/second_round/expert_review/p4_molecule_review.csv"
        )
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        expected = {
            "cas", "cas_match_status", "pubchem_cid", "pubchem_match_scope", "n_heavy_atoms", "n_fluorine", "n_oxygen",
            "n_nitrogen", "n_sulfur", "dft_esp_min_kcal_mol",
            "dft_esp_max_kcal_mol", "dft_volume_ang3",
        }
        self.assertTrue(expected.issubset(rows[0]))
        self.assertTrue(all(row["formula"] and row["mw"] for row in rows))

    def test_pubchem_identity_table_is_unique_and_cas_checked(self) -> None:
        path = (
            Path(__file__).resolve().parents[1]
            / "results/second_round/expert_review/p4_pubchem_identity.csv"
        )
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 74)
        self.assertEqual(len({row["smiles"] for row in rows}), 74)
        self.assertTrue(all(row["pubchem_cid"] for row in rows))
        self.assertEqual(
            {row["pubchem_match_scope"] for row in rows},
            {"exact_structure", "same_connectivity"},
        )
        self.assertEqual(
            sum(row["pubchem_match_scope"] == "same_connectivity" for row in rows),
            1,
        )
        self.assertTrue(
            all(valid_cas(value) for row in rows for value in row["cas"].split(";") if value)
        )


if __name__ == "__main__":
    unittest.main()
