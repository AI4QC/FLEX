# Electrolyte_ML_Project

Full-stack AI4Electrolyte workflow for fluorinated liquid-electrolyte discovery:
literature mining, molecular-space definition, space-guided molecular generation, DFT, MD, and later active learning.

![AI4Electrolyte workflow](Scheme.png)

## Repository Layout

```text
Electrolyte_ML_Project/
|-- LLM_RAG_V3/                  # Literature mining and cleaned seed extraction
|-- LLM_Insight_MM/              # LLM-assisted method and electrolyte insight mining
|-- Molecular_Space_Definition/  # Molecular-space definition and representation analysis
|-- Molecular_Space_Generation/  # Space-guided molecule generation and selection
|-- AutoDFT/                     # High-throughput quantum calculations
|-- AutoMD/                      # Liquid-phase MD workflow
|-- LLM_Virtual_Screening/       # Constrained P0-P4 multimodel screening
|-- ideas/                       # Research notes and strategy documents
`-- old_unused/                  # Historical scripts kept only for reference
```

## Current Status

> Reconstruction note (2026-08-22): GitHub content was restored at `d3956a3`.
> `LLM_Virtual_Screening` was absent from the remote branches and has been
> reconstructed from exact Codex session patches. Source, prompts, schemas, and
> tests are restored; missing paid model outputs remain explicitly missing.

1. `LLM_RAG_V3/`
   Literature extraction is complete. The cleaned seed file contains `718` literature molecules.
2. `LLM_Insight_MM/`
   LLM-assisted insight mining is organized for ML methods, descriptors, target properties, metrics, and electrolyte design rules.
3. `Molecular_Space_Definition/`
   Space analysis is complete. The main analysis set uses `680` neutral, single-component, RDKit-parseable molecules.
4. `Molecular_Space_Generation/`
   v1 generation framework is implemented. It uses rulebook injection, space-aware strategies, post-filtering, and a heuristic selector with an `llm4opt` interface stub. Current run outputs are ignored because the 20k research run is still active.
5. `AutoDFT/`
   The reusable snapshot contains `631` molecules with complete SP + ESP results from `718` total inputs. Incomplete rows are mainly due to interrupted or failed upstream calculations; `22` molecules without property output are being rerun after an MD interruption.
6. `AutoMD/`
   The reusable snapshot contains `623` collected MD result rows. Remaining entries are pending, running, or awaiting analysis rather than final rejected molecules.

## Space-Definition Conclusions

- `SMILES Transformer` is the main fine-grained chemistry space.
- `GROVER` is the graph-based corroboration space.
- `ECFP / Morgan` is the conservative structural baseline.

These conclusions are used explicitly in `Molecular_Space_Generation/`.

## Quick Start

Install the shared chemistry dependencies:

```bash
pip install -r Molecular_Space_Definition/requirements.txt
pip install -r Molecular_Space_Generation/requirements.txt
```

Run molecular-space definition:

```bash
python Molecular_Space_Definition/run_space_analysis.py \
  --methods ecfp smiles_lm smiles_transformer gnn \
  --smiles-model Molecular_Space_Definition/models/chemberta/DeepChem_ChemBERTa-77M-MTR \
  --offline-models \
  --smiles-pooling cls \
  --graph-model grover_base \
  --use-umap \
  --use-hdbscan \
  --log-level INFO
```

Run space-guided molecular generation:

```bash
python Molecular_Space_Generation/run_generation.py \
  --stage all \
  --space-dir Molecular_Space_Definition/outputs/space_analysis/selected_best_methods \
  --seed-csv Molecular_Space_Definition/outputs/space_analysis/selected_best_methods/data/analysis_dataset.csv \
  --target-unique 20000 \
  --generator-backend llm \
  --model Pro/MiniMaxAI/MiniMax-M2.5 \
  --resume \
  --max-llm-rounds 20 \
  --llm-max-retries 3 \
  --llm-rate-limit-sec 2.0 \
  --selector-backend heuristic
```

Notes:

- `template` is the local smoke-test backend. It is intended for workflow verification, not for producing the final `20k+` research library.
- The real research run should use `--generator-backend llm` with valid SiliconFlow credentials.
- `Molecular_Space_Generation/outputs/` is currently ignored because the active generation output is still evolving.

## LLM4OPT In This Repo

`LLM4OPT` here means using an LLM in the optimization and decision layer rather than as a molecular representation model.

In v1:

- `selector.py` uses a heuristic backend by default.
- An `llm4opt` role is reserved for budget allocation, boundary-candidate ranking, seed recycling, and multi-objective retention decisions.

No external LLM4OPT codebase is required in this version.

## Validation

The implemented generation smoke tests run with:

```bash
python -m unittest Molecular_Space_Generation.tests.test_generation_pipeline
```
