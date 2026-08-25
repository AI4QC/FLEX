from __future__ import annotations

import unittest

from LLM_Virtual_Screening.scripts.build_second_round_analysis import build_top20


class SecondRoundAnalysisTests(unittest.TestCase):
    def test_top20_ranking_is_deterministic(self) -> None:
        nominations = {}
        for model in ("claude", "gpt", "gemini", "qwen", "minimax"):
            for prompt in ("P1", "P2", "P3", "P4"):
                nominations[model, prompt] = [
                    {
                        "candidate_id": f"C{i:03d}",
                        "llm_score_0to100": 80 + (i % 2),
                        "normalized_local_rank": i / 100,
                        "confidence": 0.5,
                    }
                    for i in range(25)
                ]
        rows = build_top20(nominations, 20)
        self.assertEqual(len(rows), 400)
        self.assertEqual(len({(r["prompt"], r["model"], r["model_rank"]) for r in rows}), 400)
        self.assertEqual([r["candidate_id"] for r in rows[:2]], ["C023", "C021"])


if __name__ == "__main__":
    unittest.main()
