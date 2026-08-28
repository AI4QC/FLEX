# Upload Baseline

Status: **repository organization complete; screening results in progress**.

## Included

- `Literature_Mining/`: cleaned molecule extraction and processed insight mining
- `Molecular_Space_Definition/`: maintained code and curated review outputs
- `Molecular_Space_Generation/`: maintained code, final selected molecules, and manifests
- `LLM_Virtual_Screening/`: P0-P4 source, configs, schemas, scripts, tests,
  in-progress marker, and final-result directory contract
- root workflow, provenance, reproducibility, and claim-boundary documentation

## Excluded from ordinary Git

- AutoDFT and AutoMD implementations
- API credentials and local configuration
- raw literature/insight LLM scans
- screening requests, raw provider responses, per-attempt validations, retries,
  logs, caches, and checkpoints
- local model assets, large computation tables, and feature matrices
- recovery archives, manuscript drafts, and local agent work records

## Screening result handoff

The current campaign continues in ignored runtime directories. When recovery
closes, only consolidated strict-valid JSONL, comparison summaries, usage/cost
tables, and SHA256 manifests are added under
`LLM_Virtual_Screening/results/second_round/`.

FLEX naming and repository conventions are now fixed at the project-identity and
directory-layout level; see `docs/repository_conventions.md`. A `flex.*` package
namespace is still deliberately absent, but the repository now carries packaging
metadata: `pip install -e .` registers the module names, so entry points resolve
their imports without a `sys.path` bootstrap.
