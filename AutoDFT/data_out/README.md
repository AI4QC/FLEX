# AutoDFT Output Overview

This directory stores generated outputs from the AutoDFT workflow.

The current local copy is a curated snapshot for reuse and GitHub sharing. Core CSV summaries are retained in the repository, while large raw intermediates from the original HPC run are omitted.

## Current Snapshot

The final reusable dataset snapshot is aligned with the final 822-molecule
LLM_RAG_V3 clean library. The authoritative row counts are defined by
`dataset_exports/*.csv` and by the derived `analysis_outputs/*.csv` files.
Intermediate step folders may contain trace tables from the original HPC run and
are retained only when they help explain the workflow.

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
| `dataset_exports/` | final merged database table | Keep |
| `analysis_outputs/` | QC summaries and ML-ready complete-label export | Keep |

## Authoritative Final Tables

- `dataset_exports/autodft_database_clean.csv`: 822 rows, final master table.
- `analysis_outputs/autodft_ml_complete_sp_esp.csv`: 785 rows, complete `opt+SP+ESP` labels for ML.
- `analysis_outputs/dataset_summary.csv`: status and charge counts.
- `analysis_outputs/missingness_summary.csv`: column-level missingness.
- `analysis_outputs/numeric_property_summary.csv`: descriptive statistics for key DFT/ESP properties.

The final tables include successful rescue calculations from molecules that
failed in earlier passes. Use `source_selected` and `source_compute_*` columns
to distinguish base, new, and rescue calculation provenance.

The 785-row ML-ready table and the old 762-row neutral-organic table differed
only because the old neutral-organic token filter excluded 23 neutral
silicon-containing fluorinated molecules. Those molecules are chemically
reasonable electrolyte additive/solvent candidates in the current project
definition and are retained in the final complete-label ML table.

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
