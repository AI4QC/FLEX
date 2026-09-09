"""Offline regressions for English report rendering and existing-output handling."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from LLM_Virtual_Screening.scripts import analyze_p4_top20_space as p4
from LLM_Virtual_Screening.scripts import build_consensus_addon_figs as addon
from LLM_Virtual_Screening.scripts.build_consensus_analysis import write_report_brief


class ReportGenerationTests(TestCase):
    def test_nonempty_consensus_brief_and_addon(self):
        # Synthetic rows exercise rendering only, not scientific conclusions.
        candidates = pd.DataFrame([{
            "blind_id": "B046", "candidate_id": "fixture", "smiles": "C",
            "formula": "CH4", "family": "fixture", "model_count": 5,
            "display_models": "Claude + Gemini + GPT + Qwen + MiniMax",
            "practical_score": 2.0, "keep_count": 1, "cas_numbers": "",
            "reviewer_count": 5, "earliest_topN": 20,
        }])
        topn = pd.DataFrame([{
            "topN": 20, "count_ge5": 1, "count_ge4": 1,
            "count_ge3": 1, "unique_candidates": 1,
        }])
        fixed = pd.DataFrame([{
            "models": "claude;gemini;minimax", "topN": 20,
            "intersection_count": 1, "intersection_rate_of_topN": 0.05,
            "candidate_ids": "fixture",
        }])
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            write_report_brief(
                output, topn, candidates, candidates, fixed, candidates,
                {"all_match": True}, 0.1,
            )
            report = output / "report.md"
            text = report.read_text(encoding="utf-8")
            self.assertIn("| Models hitting | Which models |", text)
            self.assertIn("| 5 | Claude + Gemini + GPT + Qwen + MiniMax |", text)
            addon.update_report(report)
            first = report.read_bytes()
            addon.update_report(report)
            self.assertEqual(first, report.read_bytes())
            rendered = first.decode("utf-8")
            for image in ("top20_ge3_struct.png", "top20_ge3_space.png"):
                self.assertEqual(rendered.count(f"assets/{image}"), 1)

    def test_invalid_addon_headings_leave_report_unchanged(self):
        anchor = "## How the intersection changes as topN widens"
        for text in (
            "# \u65e7\u62a5\u544a\n",
            anchor + "\n",  # The second anchor is missing.
            anchor + "\n" + anchor + "\n",  # Ambiguous insertion point.
            anchor + " (archived)\n",  # A longer heading is not a match.
        ):
            with self.subTest(text=text), TemporaryDirectory() as tmp:
                report = Path(tmp) / "report.md"
                report.write_text(text, encoding="utf-8")
                before = report.read_bytes()
                with self.assertRaisesRegex(ValueError, "Regenerate the English report"):
                    addon.update_report(report)
                self.assertEqual(report.read_bytes(), before)

    def test_addon_rejects_legacy_report_before_loading_or_writing_assets(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "LLM_Virtual_Screening/reports/teacher_review/consensus_20260703"
            folder.mkdir(parents=True)
            (folder / "report.md").write_text("# Legacy report\n", encoding="utf-8")
            with patch.object(addon, "repo_root_from_script", return_value=root), \
                    patch.object(addon, "load_data") as load:
                with self.assertRaises(ValueError):
                    addon.main()
                load.assert_not_called()
            self.assertEqual([p.name for p in folder.iterdir()], ["report.md"])

    def test_existing_p4_readme_requires_explicit_overwrite_before_work(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            report = folder / "README.md"
            report.write_text("# Curated historical report\n", encoding="utf-8")
            args = SimpleNamespace(output_dir=folder, overwrite_readme=False)
            with patch.object(p4, "parse_args", return_value=args), \
                    patch.object(p4, "load_run") as load:
                with self.assertRaisesRegex(FileExistsError, "--overwrite-readme"):
                    p4.main()
                load.assert_not_called()
            self.assertEqual(report.read_text(encoding="utf-8"), "# Curated historical report\n")
            p4.check_readme_output(folder, overwrite=True)
            p4.check_readme_output(folder / "fresh", overwrite=False)
