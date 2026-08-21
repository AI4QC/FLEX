# Electrolyte ML Project Operating Guide

## Scope and authority

This repository supports an auditable fluorinated-electrolyte discovery
workflow spanning literature mining, molecular-space construction, staged
generation, DFT/MD evidence, LLM virtual screening, expert review, and later
electrochemical testing.

During the 2026-08 reconstruction, authority is ordered as follows:

1. tracked GitHub content at the checked-out commit;
2. validated files supplied by the user;
3. hash-verified recovery evidence under `D:\FLEX_recovery_audit_20260821`;
4. exact Codex session patches and tool receipts;
5. clearly labelled reconstruction from conversation summaries.

Never present reconstructed text or missing outputs as original artifacts.

## Current objective

Restore `LLM_Virtual_Screening` with P0-P4 Prompt/context engineering and a
runnable, strictly validated second-round screening architecture. Preserve a
short description and future score-table location for the first round, but do
not recreate missing first-round raw model output.

## Scientific boundaries

- The screening target is `long_life_li_metal_battery_additive`.
- Use only supplied candidate IDs and copy SMILES exactly. Do not generate new
  molecules or invent DFT, MD, experimental, availability, or literature data.
- DFT/LLM/review scores are selection evidence, not electrochemical proof.
- Experimental feedback applies only to the exact tested identity and stated
  protocol. Missing values remain missing.
- Keep model-facing cards and blind-review packets free of private provenance,
  reviewer identity, model identity, hidden roles, and purchasing decisions.

## Implementation and validation

- Prefer standard-library Python and existing repository dependencies.
- Keep Prompt, schema, config, validation, runtime, and accepted-composite
  interfaces explicit and versioned.
- Paid model calls, purchases, candidate selection, secret handling, and any
  change to the scientific comparison require explicit user approval.
- Before handoff, compile changed Python, run the focused virtual-screening
  tests, verify Prompt/schema consistency, scan for secrets, and inspect the
  scoped Git diff. Do not commit or push without approval.

## File safety

- Never permanently delete project material during cleanup or reconstruction.
- Move superseded project files to `_archive\YYYYMMDD_HHMMSS_<reason>\` with a
  source/destination/hash manifest. Permanent deletion requires separate user
  approval.
- Keep API credentials in ignored local files or environment variables. Never
  print, commit, or copy credentials into recovery manifests.
- Separate tracked source/config/docs from local run artifacts. Preserve exact
  requests, raw responses, selections, validations, and accepted manifests for
  any future paid campaign.

## Current reconstruction records

- `docs/project_handoff.md`
- `docs/workflow_claim_boundaries.md`
- `docs/recovery/LOSS_AND_RECONSTRUCTION.md`
- `task_plan.md`, `findings.md`, `progress.md`
