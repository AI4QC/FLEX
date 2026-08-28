# Molecular Space Generation

This module implements space-guided molecule generation on top of the curated outputs from `Molecular_Space_Definition/`.

## Design Principles

- Use `SMILES Transformer` as the main chemistry space.
- Use `GROVER` as graph-space corroboration.
- Use `ECFP` as the conservative structural baseline.
- Inject an electrolyte-oriented SMILES rulebook before generation.
- Apply RDKit-based post-filtering and space remapping after generation.
- Select final candidates with a multi-objective decision layer.

## Current Scope

- Cluster-guided staged generation is implemented with local, boundary, frontier, and open exploration depths.
- The selector uses a heuristic multi-objective decision layer with coverage, novelty, PubChem validation, and strategy-aware scoring.
- The module supports:
  - `context`
  - `generate`
  - `select`
  - `report`
  - `all`

## Inputs

- Default seed dataset:
  `Molecular_Space_Definition/outputs/space_analysis/current_822/data/analysis_dataset.csv`
- Default space directory:
  `Molecular_Space_Definition/outputs/space_analysis/current_822`

## Rulebook

The module writes two rule sources:

- `docs/electrolyte_smiles_rulebook.md`
  Human-readable guidance for LLM prompting.
- `configs/cluster_generation_plan.json`
  Machine-readable strategy plan and quotas.

## Environment Setup

Recommended setup:

```bash
conda create -n electrolyte-gen python=3.11 -y
conda activate electrolyte-gen
conda install -c conda-forge rdkit pandas numpy scikit-learn -y
pip install -r Molecular_Space_Generation/requirements.txt
pip install -e .   # registers the module names; imports fail without it
```

Configure SiliconFlow credentials:

```text
Literature_Mining/molecule_extraction/API.txt
siliconflow:YOUR_SILICONFLOW_API_KEY
```

Or use an environment variable:

```bash
export SILICONFLOW_API_KEY="YOUR_SILICONFLOW_API_KEY"
```

## Recommended Run Order

Run unit tests first:

```bash
python -m unittest Molecular_Space_Generation.tests.test_generation_pipeline
```

Run a local smoke test:

```bash
python Molecular_Space_Generation/run_generation.py \
  --stage all \
  --space-dir Molecular_Space_Definition/outputs/space_analysis/current_822 \
  --seed-csv Molecular_Space_Definition/outputs/space_analysis/current_822/data/analysis_dataset.csv \
  --target-unique 100 \
  --generator-backend template \
  --selector-backend heuristic
```

The `template` backend keeps PubChem validation disabled by default so smoke tests do not depend on network access.

Run a small MiniMax-M2.5 LLM pilot:

```bash
python Molecular_Space_Generation/run_generation.py \
  --stage all \
  --space-dir Molecular_Space_Definition/outputs/space_analysis/current_822 \
  --seed-csv Molecular_Space_Definition/outputs/space_analysis/current_822/data/analysis_dataset.csv \
  --target-unique 200 \
  --generator-backend llm \
  --selector-backend heuristic \
  --model Pro/MiniMaxAI/MiniMax-M2.5 \
  --no-resume \
  --oversample-factor 2.5 \
  --adaptive-generation \
  --llm-workers 4 \
  --llm-max-retries 3 \
  --llm-rate-limit-sec 1.0
```

For the `llm` backend, PubChem CID validation is enabled by default through `--pubchem-validation auto`. Only candidates with a PubChem CID pass the final rule filter; transient PubChem failures are marked as pending and excluded from final selection until a later rerun can verify them.

The completed 10-stage research run is stored under:

```text
Molecular_Space_Generation/outputs/staged_generation_20k_current822/
```

Canonical stage selected counts:

| Stage | Selected molecules |
| --- | ---: |
| 1 | 2000 |
| 2 | 3489 |
| 3 | 2000 |
| 4 | 2150 |
| 5 | 2374 |
| 6 | 2503 |
| 7 | 2212 |
| 8 | 2316 |
| 9 | 2446 |
| 10 | 2015 |

Final total: 23,505 generated PubChem-validated molecules plus the 822-molecule seed library, giving the 24,327-molecule final space.

Run a new research job only when starting a new experiment:

```bash
python Molecular_Space_Generation/run_generation.py \
  --stage all \
  --space-dir Molecular_Space_Definition/outputs/space_analysis/current_822 \
  --seed-csv Molecular_Space_Definition/outputs/space_analysis/current_822/data/analysis_dataset.csv \
  --target-unique 20000 \
  --generator-backend llm \
  --selector-backend heuristic \
  --model Pro/MiniMaxAI/MiniMax-M2.5 \
  --resume \
  --oversample-factor 2.5 \
  --adaptive-generation \
  --llm-workers 4 \
  --max-llm-rounds 20 \
  --llm-max-retries 3 \
  --llm-rate-limit-sec 1.0
```

The speed controls are:

- `--oversample-factor`: raw LLM proposals per final target. Lower values reduce first-pass API calls; `2.5` is a practical 200-run comparison value after the previous `4.5` run.
- `--adaptive-generation`: if selection is short, later rounds generate only shortage-driven refill candidates instead of expanding every strategy again.
- `--llm-workers`: parallel LLM batch workers. Start with `4`; reduce to `2` if the provider rate-limits or timeouts increase.
- `--llm-rate-limit-sec`: minimum spacing between API request starts across workers.

Useful PubChem controls:

```bash
  --pubchem-validation auto \
  --pubchem-timeout-sec 15 \
  --pubchem-max-retries 2 \
  --pubchem-rate-limit-sec 0.25
```

Use `--pubchem-validation off` only for diagnostic compatibility runs.

Resume a stopped LLM run:

```bash
python Molecular_Space_Generation/run_generation.py \
  --stage all \
  --space-dir Molecular_Space_Definition/outputs/space_analysis/current_822 \
  --seed-csv Molecular_Space_Definition/outputs/space_analysis/current_822/data/analysis_dataset.csv \
  --target-unique 20000 \
  --generator-backend llm \
  --selector-backend heuristic \
  --model Pro/MiniMaxAI/MiniMax-M2.5 \
  --resume
```

## CLI Notes

- Default LLM model: `Pro/MiniMaxAI/MiniMax-M2.5`
- Supported backends:
  - `template` for smoke testing
  - `llm` for research generation
- Useful control flags:
  - `--model`
  - `--resume` / `--no-resume`
  - `--oversample-factor`
  - `--adaptive-generation`
  - `--max-llm-rounds`
  - `--llm-max-retries`
  - `--llm-workers`
  - `--llm-rate-limit-sec`
  - `--llm-retry-base-sec`
  - `--llm-enable-thinking`
  - `--pubchem-validation`
  - `--pubchem-timeout-sec`
  - `--pubchem-max-retries`
  - `--pubchem-rate-limit-sec`

## Outputs

The module writes generated artifacts under `outputs/`. The cleaned repository snapshot keeps final selected molecules, reports, manifests, and canonical stage handoff inputs. Raw LLM outputs, filtered intermediates, PubChem caches, checkpoints, and LLM logs are local-only runtime artifacts.

Authoritative final review outputs:

- `outputs/staged_generation_20k_current822/RESULTS_HANDOFF.md`
- `outputs/staged_generation_20k_current822/staged_auto_run_manifest.json`
- `outputs/staged_generation_20k_current822/stage_*/final/candidates_selected_20k.csv`
- `outputs/staged_generation_20k_current822/stage_*/reports/`
- `outputs/staged_generation_20k_current822/space_inputs/stage_10_expanded_24327.csv`
- `outputs/staged_generation_20k_current822/space_inputs/stage_10_expanded_24327.jsonl`

Local-only debugging and resumable-run artifacts:

- `raw/`
- `filtered/`
- `llm_logs/`
- `checkpoints/`
- `pubchem/`

Keep raw LLM logs, checkpoints, and caches local unless they are explicitly needed for reproducibility.

## How To Inspect A Run

- Final selected library:
  `outputs/staged_generation_20k_current822/stage_10_target_2000/final/candidates_selected_20k.csv`
- Coverage summary:
  `outputs/staged_generation_20k_current822/stage_10_target_2000/reports/space_coverage_summary.csv`
- Run configuration and counts:
  `outputs/staged_generation_20k_current822/staged_auto_run_manifest.json`

## LLM4OPT Position

In this repository, `LLM4OPT` is the optimization and decision layer:

- coverage-gap summarization
- strategy budget recommendation
- boundary-candidate ranking
- next-round seed selection

It is not treated as a molecular representation model.

## Testing

```bash
python -m unittest Molecular_Space_Generation.tests.test_generation_pipeline
```

The `template` backend is intended only for smoke testing and local verification.
The final large-scale candidate library should be generated with the `llm` backend.
