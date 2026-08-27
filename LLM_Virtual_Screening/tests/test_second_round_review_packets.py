from __future__ import annotations

import csv
import unittest
from pathlib import Path

from LLM_Virtual_Screening.scripts.build_second_round_review_packets import (
    INSIGHT_SCORES,
    MOLECULE_SCORES,
    stable_order,
)


class SecondRoundReviewPacketTests(unittest.TestCase):
    def test_stable_order_is_repeatable(self) -> None:
        values = {"A", "B", "C", "D"}
        first = stable_order(values, 20260826, "gpt")
        self.assertEqual(first, stable_order(values, 20260826, "gpt"))
        self.assertEqual(set(first), values)

    def test_review_html_keeps_molecule_and_insight_guidance_separate(self) -> None:
        html = (
            Path(__file__).resolve().parents[1]
            / "results/second_round/expert_review/second_round_expert_review.html"
        ).read_text(encoding="utf-8")
        self.assertIn('id="moleculeRubric"', html)
        self.assertIn('id="insightRubric"', html)
        self.assertIn("Score the molecule itself", html)
        self.assertIn("Score the quality of each written explanation", html)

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


if __name__ == "__main__":
    unittest.main()
