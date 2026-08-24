# FLEX

**FLEX** - an LLM-assisted pipeline for traceable fluorinated liquid-electrolyte
discovery.

The pipeline runs from literature-derived molecules and design insights, through
molecular-space definition and expansion, to multi-model virtual screening. Every
stage keeps its evidence separable: outputs carry source paths and SHA256
manifests, and a claim made at one stage is never silently promoted to another.
See `docs/workflow_claim_boundaries.md` and `docs/repository_conventions.md`.

## Workflow

```text
Literature molecules + design insights
                |
                v
Molecular-space definition and generation
                |
                v
External DFT property labels
                |
                v
P0-P4 multi-model virtual screening
```

## Repository layout

```text
FLEX/
|-- Literature_Mining/
|   |-- molecule_extraction/   # literature molecules and cleaned seed library
|   `-- insight_mining/        # electrolyte and ML-method insight extraction
|-- Molecular_Space_Definition/
|-- Molecular_Space_Generation/
|-- LLM_Virtual_Screening/
|-- docs/
`-- README.md
```

AutoDFT and AutoMD implementations are maintained separately. This repository
records their exported property tables only as external, hash-traceable inputs
when required by the screening workflow.

## Maintained outputs

- Literature mining: cleaned fluorinated-electrolyte seed library and insight
  summaries.
- Molecular-space definition: curated representations, projections, clusters,
  and review reports.
- Molecular-space generation: the final 23,505 generated molecules and staged
  provenance, combined with the 822-molecule seed library into the 24,327-row
  final space.
- Virtual screening: paired P0-P4 Prompts, strict candidate validation,
  provider-safe execution, accepted-result aggregation, and comparative review
  outputs.

## Current status

The second-round P1-P4 screening campaign is still completing strict-valid
failed-batch recovery. Source code and frozen successes are maintained, but the
final five-model composites and comparison reports are not yet publication
complete. See `LLM_Virtual_Screening/IN_PROGRESS.md`.

Runtime payloads, raw responses, retry logs, API credentials, local model
assets, and large external computation tables are intentionally excluded from
ordinary Git. Final accepted JSONL files, summaries, and SHA256 manifests will
be added under `LLM_Virtual_Screening/results/second_round/`.

## Validation

Run the focused checks from the repository root:

```powershell
python -m unittest Molecular_Space_Generation.tests.test_generation_pipeline
python -m unittest discover -s LLM_Virtual_Screening/tests -p "test_*.py"
```

Module-specific setup and commands are documented in each module README.
