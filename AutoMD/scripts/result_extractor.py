# script/result_extractor.py
import csv
from pathlib import Path

class ResultExtractor:
    PROPERTIES = ["Density", "Potential", "Enthalpy", "Temperature", "Volume"]
    PROPERTY_UNITS = {
        "Density": "kg/m^3",
        "Potential": "kJ/mol",
        "Enthalpy": "kJ/mol",
        "Temperature": "K",
        "Volume": "nm^3",
    }
    @staticmethod
    def parse_extracted_logs(work_dir: Path, mol_name: str) -> dict:
        results = {"Molecule": mol_name}
        
        for prop in ResultExtractor.PROPERTIES:
            log_file = work_dir / f"energy_{prop}.log"
            val, err = None, None
            if log_file.exists():
                with open(log_file, "r") as f:
                    for line in f:
                        if line.strip().startswith(prop):
                            parts = line.split()
                            try:
                                val = float(parts[1])
                                err = float(parts[2]) if len(parts) > 2 else 0.0
                            except ValueError:
                                pass
            results[f"{prop}_Mean"] = val
            results[f"{prop}_Err"] = err
            results[f"{prop}_Unit"] = ResultExtractor.PROPERTY_UNITS.get(prop, "")

        return results

    @staticmethod
    def write_molecule_summary_csv(work_dir: Path, result: dict):
        out_file = work_dir / "Properties_Summary.csv"
        ordered = list(ResultExtractor.PROPERTIES)
        extras = []
        for k in result.keys():
            if k.endswith("_Mean"):
                prop = k[:-5]
                if prop not in ordered and prop not in extras:
                    extras.append(prop)
        ordered.extend(sorted(extras))

        with open(out_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Property", "Mean", "Error", "Unit"])
            for prop in ordered:
                writer.writerow(
                    [
                        prop,
                        result.get(f"{prop}_Mean"),
                        result.get(f"{prop}_Err"),
                        result.get(f"{prop}_Unit", ResultExtractor.PROPERTY_UNITS.get(prop, "")),
                    ]
                )
