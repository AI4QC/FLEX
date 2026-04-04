# AutoDFT Output Overview

This directory stores generated outputs from the AutoDFT workflow.

The current local copy is a curated snapshot for reuse and GitHub sharing. Core CSV summaries are retained in the repository, while large raw intermediates from the original HPC run are omitted.

## Current Snapshot

| Folder | Current contents in this repository snapshot | Recommendation |
| --- | --- | --- |
| `step1_structure_validation/` | `step1_valid_molecules.csv` retained as the validated input table | Keep |
| `step2_conformers/optimized_structures/` | CREST-optimized conformers retained for downstream reuse | Keep |
| `step3_audit/` | optimization audit tables | Keep |
| `step3_gaussian_inputs/opt_freq/logs/` | retained locally for traceability, not committed by default | Local only |
| `step4_audit/` | SP audit tables | Keep |
| `step4_single_point/inputs/logs/` | retained locally for traceability, not committed by default | Local only |
| `step5_wavefunction/step5_esp_results.csv` | summarized ESP extraction results | Keep |
| `step6_parsed_results/` | parsed Gaussian result tables | Keep |
| `dataset_exports/` | merged database tables | Keep |
| `analysis_outputs/` | QC summaries and seed-pool exports | Keep |

## Not Included In This Snapshot

These files may exist in the original HPC run directory or local backup, but are intentionally not committed in the GitHub version:

- `step2_conformers/logs/`
- `step2_summary.csv`
- `step3_gaussian_inputs/opt_freq/logs/`
- `step4_single_point/inputs/logs/`
- Gaussian `*.chk`
- formatted checkpoint `*.fchk`
- temporary Slurm `*.out` and `*.err`
- temporary working directories
- raw ESP text collections when the summary CSV is already retained

## Notes

- The folder name `step3_gaussian_inputs/opt_freq/` is historical. In practice it serves as the main working directory for the Gaussian optimization stage.
- Different runs may keep slightly different intermediate files. The exported database and parsed summary tables are the authoritative reusable outputs.
- Large generated files under `data_out/` are ignored by the project `.gitignore` and should generally be archived separately rather than committed to GitHub.
