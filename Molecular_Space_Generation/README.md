# Molecular Space Generation

This module implements space-guided molecule generation on top of the curated outputs from `Molecular_Space_Definition/`.

## Design Principles

- Use `SMILES Transformer` as the main chemistry space.
- Use `GROVER` as graph-space corroboration.
- Use `ECFP` as the conservative structural baseline.
- Inject an electrolyte-oriented SMILES rulebook before generation.
- Apply RDKit-based post-filtering and space remapping after generation.
- Select final candidates with a multi-objective decision layer.

## v1 Scope

- Three strategies are implemented:
  - Strategy A: conservative expansion
  - Strategy B: bridge expansion
  - Strategy C: frontier exploration
- The selector provides:
  - `heuristic` backend
  - reserved `llm4opt` interface stub
- The module supports:
  - `context`
  - `generate`
  - `select`
  - `report`
  - `all`

## Inputs

- Default seed dataset:
  `Molecular_Space_Definition/outputs/space_analysis/selected_best_methods/data/analysis_dataset.csv`
- Default space directory:
  `Molecular_Space_Definition/outputs/space_analysis/selected_best_methods`

## Rulebook

The module writes two rule sources:

- `docs/electrolyte_smiles_rulebook.md`
  Human-readable guidance for LLM prompting.
- `configs/cluster_generation_plan.json`
  Machine-readable strategy plan and quotas.

## Environment Setup

Recommended setup:

```powershell
conda create -n electrolyte-gen python=3.11 -y
conda activate electrolyte-gen
conda install -c conda-forge rdkit pandas numpy scikit-learn -y
pip install -r Molecular_Space_Generation/requirements.txt
```

Configure SiliconFlow credentials:

```text
LLM_RAG_V3/API.txt
siliconflow:YOUR_SILICONFLOW_API_KEY
```

Or use an environment variable:

```powershell
$env:SILICONFLOW_API_KEY="YOUR_SILICONFLOW_API_KEY"
```

## Recommended Run Order

Run unit tests first:

```powershell
python -m unittest Molecular_Space_Generation.tests.test_generation_pipeline
```

Run a local smoke test:

```powershell
python Molecular_Space_Generation/run_generation.py `
  --stage all `
  --space-dir Molecular_Space_Definition/outputs/space_analysis/selected_best_methods `
  --seed-csv Molecular_Space_Definition/outputs/space_analysis/selected_best_methods/data/analysis_dataset.csv `
  --target-unique 100 `
  --generator-backend template `
  --selector-backend heuristic
```

The `template` backend keeps PubChem validation disabled by default so smoke tests do not depend on network access.

Run a small MiniMax-M2.5 LLM pilot:

```powershell
python Molecular_Space_Generation/run_generation.py `
  --stage all `
  --space-dir Molecular_Space_Definition/outputs/space_analysis/selected_best_methods `
  --seed-csv Molecular_Space_Definition/outputs/space_analysis/selected_best_methods/data/analysis_dataset.csv `
  --target-unique 200 `
  --generator-backend llm `
  --selector-backend heuristic `
  --model Pro/MiniMaxAI/MiniMax-M2.5 `
  --no-resume `
  --oversample-factor 2.5 `
  --adaptive-generation `
  --llm-workers 4 `
  --llm-max-retries 3 `
  --llm-rate-limit-sec 1.0
```

For the `llm` backend, PubChem CID validation is enabled by default through `--pubchem-validation auto`. Only candidates with a PubChem CID pass the final rule filter; transient PubChem failures are marked as pending and excluded from final selection until a later rerun can verify them.

Run the 20k research job:

```powershell
python Molecular_Space_Generation/run_generation.py `
  --stage all `
  --space-dir Molecular_Space_Definition/outputs/space_analysis/selected_best_methods `
  --seed-csv Molecular_Space_Definition/outputs/space_analysis/selected_best_methods/data/analysis_dataset.csv `
  --target-unique 20000 `
  --generator-backend llm `
  --selector-backend heuristic `
  --model Pro/MiniMaxAI/MiniMax-M2.5 `
  --resume `
  --oversample-factor 2.5 `
  --adaptive-generation `
  --llm-workers 4 `
  --max-llm-rounds 20 `
  --llm-max-retries 3 `
  --llm-rate-limit-sec 1.0
```

The speed controls are:

- `--oversample-factor`: raw LLM proposals per final target. Lower values reduce first-pass API calls; `2.5` is a practical 200-run comparison value after the previous `4.5` run.
- `--adaptive-generation`: if selection is short, later rounds generate only shortage-driven refill candidates instead of expanding every strategy again.
- `--llm-workers`: parallel LLM batch workers. Start with `4`; reduce to `2` if the provider rate-limits or timeouts increase.
- `--llm-rate-limit-sec`: minimum spacing between API request starts across workers.

Useful PubChem controls:

```powershell
  --pubchem-validation auto `
  --pubchem-timeout-sec 15 `
  --pubchem-max-retries 2 `
  --pubchem-rate-limit-sec 0.25
```

Use `--pubchem-validation off` only for diagnostic compatibility runs.

Resume a stopped LLM run:

```powershell
python Molecular_Space_Generation/run_generation.py `
  --stage all `
  --space-dir Molecular_Space_Definition/outputs/space_analysis/selected_best_methods `
  --seed-csv Molecular_Space_Definition/outputs/space_analysis/selected_best_methods/data/analysis_dataset.csv `
  --target-unique 20000 `
  --generator-backend llm `
  --selector-backend heuristic `
  --model Pro/MiniMaxAI/MiniMax-M2.5 `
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

The module writes all generated artifacts under `outputs/`. This directory is ignored in the current PR because the large 20k research generation run is still active.

Expected final review outputs after the run is frozen:

- `outputs/generation/final/candidates_selected_20k.csv`
- `outputs/generation/reports/selection_summary.md`
- `outputs/generation/reports/space_coverage_summary.csv`
- `outputs/generation/reports/run_manifest.json`

Debugging and resumable-run artifacts:

- `outputs/generation/raw/candidates_raw.jsonl`
- `outputs/generation/filtered/candidates_filtered.csv`
- `outputs/generation/llm_logs/prompts/`
- `outputs/generation/llm_logs/responses/`
- `outputs/generation/llm_logs/failures/failed_batches.jsonl`
- `outputs/generation/checkpoints/llm_success_batches.jsonl`
- `outputs/generation/pubchem/pubchem_cache.jsonl`
- `outputs/generation/pubchem/pubchem_pending.jsonl`

When the active generation run is complete, copy or publish only the frozen final CSV and concise report files needed for review. Keep raw LLM logs, checkpoints, and caches local unless they are explicitly needed for reproducibility.

## How To Inspect A Run

- Final selected library:
  `outputs/generation/final/candidates_selected_20k.csv`
- Coverage summary:
  `outputs/generation/reports/space_coverage_summary.csv`
- Run configuration and counts:
  `outputs/generation/reports/run_manifest.json`
- Failed LLM batches:
  `outputs/generation/llm_logs/failures/failed_batches.jsonl`
- Saved prompts:
  `outputs/generation/llm_logs/prompts/`
- Saved raw responses:
  `outputs/generation/llm_logs/responses/`

## LLM4OPT Position

In this repository, `LLM4OPT` is the optimization and decision layer:

- coverage-gap summarization
- strategy budget recommendation
- boundary-candidate ranking
- next-round seed selection

It is not treated as a molecular representation model.

## Testing

```powershell
python -m unittest Molecular_Space_Generation.tests.test_generation_pipeline
```

The `template` backend is intended only for smoke testing and local verification.
The final large-scale candidate library should be generated with the `llm` backend.
