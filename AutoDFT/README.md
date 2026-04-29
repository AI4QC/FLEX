# AutoDFT-Fluoro

Automated high-throughput DFT workflow for fluorinated electrolyte molecules.

The current pipeline covers:

1. SMILES preprocessing and initial 3D generation
2. CREST conformer search
3. Gaussian `opt+freq`
4. Gaussian single-point energy
5. Multiwfn ESP analysis
6. Gaussian/Multiwfn result parsing
7. Database export
8. Seed-pool analysis and export

## Workflow

| Step | Script | Purpose |
| --- | --- | --- |
| 1 | `script/step1_preprocess.py` | Validate SMILES, assign charge, generate initial 3D structures |
| 2 | `script/step2_run_crest.py` | Run CREST conformer search |
| 3a | `script/step3_gen_gaussian.py` | Generate Gaussian `opt+freq` inputs from CREST structures |
| 3b | `script/step3_scheduler.py` | Submit `opt+freq` jobs to Slurm with queue throttling |
| 3c | `script/step3_audit.py` | Audit `opt+freq` completion and failures |
| 4a | `script/step4_gen_sp.py` | Generate SP inputs from completed `opt+freq` logs |
| 4b | `script/step4_run_scheduler.py` | Submit SP jobs to Slurm with queue throttling |
| 4c | `script/step4_audit.py` | Audit SP completion and failures |
| 5 | `script/step5_run_multiwfn.py` | Run `formchk` and Multiwfn ESP analysis |
| 6 | `script/step6_parse_gaussian_results.py` | Parse Gaussian logs into structured CSVs |
| 7 | `script/step7_build_dataset.py` | Build final clean database exports |
| 8a | `script/step8_analyze_dataset.py` | Generate QC summaries for the database |
| 8b | `script/step8_filter_candidates.py` | Export complete seed-pool subsets for downstream expansion |

## Computational Setup

| Stage | Method |
| --- | --- |
| Conformer search | `GFN2-xTB/CREST` |
| Optimization + frequency | `B3LYP-D3(BJ)/6-311+G(d,p)` + `SMD(acetonitrile)` |
| Single-point energy | `B3LYP-D3(BJ)/def2-TZVP` + `SMD(acetonitrile)` |
| Surface analysis | `Multiwfn` |

## Typical Usage

### 1. Build Gaussian optimization inputs

```bash
python script/step3_gen_gaussian.py
python script/step3_scheduler.py
python script/step3_audit.py
```

### 2. Build and run single-point calculations

```bash
python script/step4_gen_sp.py
python script/step4_run_scheduler.py
python script/step4_audit.py
```

### 3. Run ESP analysis

```bash
python script/step5_run_multiwfn.py
```

### 4. Parse and export the database

```bash
python script/step6_parse_gaussian_results.py
python script/step7_build_dataset.py
python script/step8_analyze_dataset.py
python script/step8_filter_candidates.py
```

## Output Files

This repository is intended to be GitHub-friendly. In practice, the most important reusable outputs are the parsed tables and final database exports rather than all raw HPC intermediates.

The committed result snapshot includes:

- `data_out/step1_structure_validation/step1_valid_molecules.csv`
- `data_out/step3_audit/*.csv`
- `data_out/step4_audit/*.csv`
- `data_out/step5_wavefunction/step5_esp_results.csv`
- `data_out/step6_parsed_results/*.csv`
- `data_out/dataset_exports/*.csv`
- `data_out/analysis_outputs/*.csv`
- `data_out/analysis_outputs/dataset_analysis_summary.md`

The main exported tables are:

```text
AutoDFT/data_out/dataset_exports/
- autodft_database_clean.csv
- autodft_database_full.csv
- autodft_metadata.csv
- autodft_properties.csv
```

The seed-pool and QC outputs are:

```text
AutoDFT/data_out/analysis_outputs/
- dataset_summary.csv
- missingness_summary.csv
- numeric_property_summary.csv
- complete_sp_esp_dataset.csv
- neutral_complete_dataset.csv
- seed_pool_complete_sp_esp.csv
- seed_pool_neutral_complete.csv
- seed_pool_neutral_organic_complete.csv
- dataset_analysis_summary.md
```

## Current Result Summary

The current snapshot starts from `718` input molecules. The reusable DFT table contains `631` molecules with complete single-point and ESP results, `4` molecules with single-point results but no ESP, `25` molecules stopped after geometry optimization, and `58` molecules without a valid optimization result.

The missing property rows are therefore not random omissions. They mainly come from upstream calculation interruption or chemistry/SCF failures that prevented the later SP, wavefunction, or ESP parsing stages. The `22` molecules currently lacking property output were affected by an MD-stage interruption and are being rerun.

## Notes

- The folder name `step3_gaussian_inputs/opt_freq/` is historical. In practice it stores not only Gaussian inputs, but also the main `opt+freq` working files such as logs and checkpoint files.
- The local `data_out/` snapshot is a curated subset of the original HPC outputs. Core CSV summaries are committed, while large raw intermediates remain excluded.
- Large generated files under `data_out/` are not intended for GitHub. See `.gitignore` and `data_out/README.md`.
- Cluster-specific submission is handled by `script/slurm-g16.sh` and the Slurm feeder utilities.
