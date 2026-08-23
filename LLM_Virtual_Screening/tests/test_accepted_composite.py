import json
import tempfile
import unittest
from pathlib import Path

from LLM_Virtual_Screening.scripts.build_accepted_composite import build_rows, load_layers


class AcceptedCompositeTests(unittest.TestCase):
    def test_second_round_config_accepts_p1_to_p4(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "sources.json"
            path.write_text(
                json.dumps({phase: [] for phase in ("P1", "P2", "P3", "P4")}),
                encoding="utf-8",
            )
            self.assertEqual(tuple(load_layers(path)), ("P1", "P2", "P3", "P4"))

    def test_ordered_layers_fill_each_phase_once(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            phases = {}
            for phase in ("P0", "P1", "P2", "P3", "P4"):
                validation = root / phase / "validation"
                selection = root / phase / "selection"
                validation.mkdir(parents=True)
                selection.mkdir(parents=True)
                for part in ("p001", "p002"):
                    stem = f"{part}_model_rep1.selection"
                    (selection / f"{stem}.json").write_text("{}", encoding="utf-8")
                    report = {"valid": True, "error_count": 0, "selected_count": 12}
                    (validation / f"{stem}.validation.json").write_text(
                        json.dumps(report), encoding="utf-8"
                    )
                phases[phase] = [{
                    "label": "primary",
                    "validation_dir": str(validation),
                    "selection_dir": str(selection),
                }]
            rows = build_rows(phases, expected_parts=2)
            self.assertEqual(len(rows), 10)
            self.assertEqual(len({(row["phase"], row["part"]) for row in rows}), 10)


if __name__ == "__main__":
    unittest.main()
