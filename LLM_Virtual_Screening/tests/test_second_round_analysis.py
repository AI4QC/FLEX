from __future__ import annotations

import json
import unittest
from pathlib import Path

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

    def test_public_figures_use_one_format(self) -> None:
        figure_dir = (
            Path(__file__).resolve().parents[1]
            / "results/second_round/figures"
        )
        manifest = json.loads((figure_dir / "manifest.json").read_text(encoding="utf-8"))
        figure_paths = [item["path"] for item in manifest["artifacts"] if item["path"].startswith(("prompt_", "cross_"))]
        self.assertEqual(figure_paths, [
            "prompt_space_and_consensus.png",
            "cross_round_consensus_structures.png",
        ])
        self.assertFalse(any(figure_dir.glob("*.pdf")))
        self.assertFalse(any(figure_dir.glob("*.svg")))


if __name__ == "__main__":
    unittest.main()
