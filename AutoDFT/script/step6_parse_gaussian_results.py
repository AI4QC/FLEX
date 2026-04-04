import glob
import os
import pandas as pd

from dft_result_utils import (
    parse_charge_and_multiplicity_from_gjf,
    parse_gaussian_log,
    parse_route_from_gjf,
    write_xyz,
)


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

STEP3_INPUT_DIR = os.path.join(PROJECT_ROOT, "data_out", "step3_gaussian_inputs", "opt_freq")
STEP3_LOG_DIR = os.path.join(STEP3_INPUT_DIR, "logs")

STEP4_INPUT_DIR = os.path.join(PROJECT_ROOT, "data_out", "step4_single_point", "inputs")
STEP4_LOG_DIR = os.path.join(STEP4_INPUT_DIR, "logs")

OUTPUT_DIR = os.path.join(PROJECT_ROOT, "data_out", "step6_parsed_results")
OPT_GEOM_DIR = os.path.join(OUTPUT_DIR, "optimized_xyz")


def build_step3_records():
    records = []
    os.makedirs(OPT_GEOM_DIR, exist_ok=True)

    for log_path in sorted(glob.glob(os.path.join(STEP3_LOG_DIR, "*.log"))):
        mol_id = os.path.splitext(os.path.basename(log_path))[0]
        gjf_path = os.path.join(STEP3_INPUT_DIR, f"{mol_id}.gjf")
        parsed = parse_gaussian_log(log_path)
        route = parse_route_from_gjf(gjf_path)
        input_charge, input_mult = parse_charge_and_multiplicity_from_gjf(gjf_path)

        xyz_path = os.path.join(OPT_GEOM_DIR, f"{mol_id}.xyz")
        xyz_saved = write_xyz(parsed.get("optimized_geometry_xyz"), xyz_path)

        records.append({
            "molecule_id": mol_id,
            "opt_log_path": log_path,
            "opt_gjf_path": gjf_path if os.path.exists(gjf_path) else None,
            "opt_level_of_theory": route,
            "formal_charge": parsed.get("charge", input_charge),
            "multiplicity": parsed.get("multiplicity", input_mult),
            "opt_converged": parsed.get("converged"),
            "imag_freq_count": parsed.get("imag_freq_count"),
            "optimized_xyz_path": xyz_path if xyz_saved else None,
            "electronic_energy_opt_hartree": parsed.get("electronic_energy_hartree"),
            "electronic_energy_opt_eV": parsed.get("electronic_energy_eV"),
            "HOMO_hartree": parsed.get("homo_hartree"),
            "LUMO_hartree": parsed.get("lumo_hartree"),
            "gap_hartree": parsed.get("gap_hartree"),
            "HOMO_eV": parsed.get("homo_eV"),
            "LUMO_eV": parsed.get("lumo_eV"),
            "gap_eV": parsed.get("gap_eV"),
            "dipole_moment_debye": parsed.get("dipole_moment_debye"),
            "ZPVE_hartree": parsed.get("zpve_hartree"),
            "U0_hartree": parsed.get("u0_hartree"),
            "U298_hartree": parsed.get("u298_hartree"),
            "H298_hartree": parsed.get("h298_hartree"),
            "G298_hartree": parsed.get("g298_hartree"),
            "Cv_cal_mol_K": parsed.get("cv_cal_mol_k"),
        })

    return records


def build_step4_records():
    records = []

    for log_path in sorted(glob.glob(os.path.join(STEP4_LOG_DIR, "*.log"))):
        mol_id = os.path.splitext(os.path.basename(log_path))[0]
        gjf_path = os.path.join(STEP4_INPUT_DIR, f"{mol_id}.gjf")
        parsed = parse_gaussian_log(log_path)
        route = parse_route_from_gjf(gjf_path)
        input_charge, input_mult = parse_charge_and_multiplicity_from_gjf(gjf_path)

        records.append({
            "molecule_id": mol_id,
            "sp_log_path": log_path,
            "sp_gjf_path": gjf_path if os.path.exists(gjf_path) else None,
            "sp_level_of_theory": route,
            "sp_formal_charge": parsed.get("charge", input_charge),
            "sp_multiplicity": parsed.get("multiplicity", input_mult),
            "sp_converged": parsed.get("converged"),
            "electronic_energy_sp_hartree": parsed.get("electronic_energy_hartree"),
            "electronic_energy_sp_eV": parsed.get("electronic_energy_eV"),
        })

    return records


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    step3_records = build_step3_records()
    step4_records = build_step4_records()

    step3_df = pd.DataFrame(step3_records)
    step4_df = pd.DataFrame(step4_records)

    step3_csv = os.path.join(OUTPUT_DIR, "step6_opt_results.csv")
    step4_csv = os.path.join(OUTPUT_DIR, "step6_sp_results.csv")

    step3_df.to_csv(step3_csv, index=False)
    step4_df.to_csv(step4_csv, index=False)

    if not step3_df.empty or not step4_df.empty:
        merged_df = step3_df.merge(step4_df, on="molecule_id", how="outer")
        merged_csv = os.path.join(OUTPUT_DIR, "step6_gaussian_results_merged.csv")
        merged_df.to_csv(merged_csv, index=False)
        print(f"Saved merged Gaussian results to: {merged_csv}")
    else:
        print("No Gaussian log files found to parse.")

    print(f"Saved opt results to: {step3_csv}")
    print(f"Saved sp results to: {step4_csv}")


if __name__ == "__main__":
    main()
