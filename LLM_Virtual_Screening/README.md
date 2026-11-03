# DFT-Informed Multi-Model Virtual Screening

This reconstructed module supports candidate-card preparation, paired P0-P4
Prompt/context variants, provider payloads, strict candidate-ID/SMILES
validation, resumable model execution, usage reporting, and accepted-result
aggregation for lithium-metal electrolyte additive screening.

## Evidence and run status

- Source code, schemas, configs, and tests were rebuilt from exact Codex session
  file content and chronological patches.
- GitHub `main` and the only remote feature branch did not contain this module.
- The P1-P4 five-model campaign and molecule-level expert review are complete;
  see `STATUS.md` and `results/`.
- The v004 candidate cards were rebuilt byte-for-byte: both CSV and JSONL
  SHA256 values match the historical manifest. The generated-only 21,131-card
  batch and deterministic 212-part split were also restored.
- User-supplied P0-P3 delivery copies match the reconstructed scientific text.
  The maintained copies add only four common output-reliability checks. P4 is
  reconstructed from the exact historical builder, feedback config, schema,
  and tests.

## Paper closeout data

The four-endpoint committee assessment, P5 screening, and the 13-molecule
prospective DFT check are complete. Curated numerical records are in
`results/committee/`, `results/third_round/`, `data/experimental/`, and
`data/validation/`. Paper P5 retains the internal P6 prompt identifier in
`prompts/li_metal_additive_v009_p6.json`. The exact JSON prompt is preserved.
See `../docs/paper_reproduction.md`, `../docs/curation.md`, and
`../docs/repo_closeout_audit.md` for coverage, offline checks and release status.
No new screening or quantum-chemical calculations are needed for this export.

## P0-P4

| Variant | Added context |
|---|---|
| P0 | No experimental feedback; paired second-round baseline |
| P1 | Positive B031 feedback only |
| P2 | B031 positive, B016 negative, and B034 mixed feedback |
| P3 | P2 plus human-reviewed transferable insights |
| P4 | P3 plus 0-3 grounded innovation hypotheses |

All variants retain the same target, card fields, scoring contract,
`temperature=0.5`, and strict output checks. Provider model IDs are injected by
the model registry, not hardcoded in the Prompt.

## First-round reference

The v006 baseline used five models over 212 fixed parts. Five model Top20 lists
were selected after a common Top200 commercial-evidence pass using 90% model
rank and 10% availability, then deduplicated into a 75-candidate blind-review
union. The project-specific Top20 intersection is support from at least 3/5
lists. The five equal reviewers are `reviewer1` through `reviewer5`;
missing scores normalize to `1` and missing decisions to `uncertain`. See
`docs/first_round_reference.md`.

## Iterative expert and experimental loop

1. In the first round, five models rank eligible candidates; each model's
   Top200 receives the common commercial-evidence annotation and 90/10
   re-ranking before its Top20 enters the blinded expert-review union.
2. Expert scores and confirmed procurement/synthesis feasibility determine the
   experimentally prioritized subset. Experimental outcomes are retained as
   candidate-specific evidence rather than generalized automatically.
3. The second round evaluates P1-P4 Prompt/context arms over the same frozen
   candidate cards. Every arm uses the same Top200 availability pass and Top20
   rule, so molecular-space and consensus comparisons follow one protocol.
4. Blinded matched P1-P4 explanations are scored separately for evidence,
   specificity, mechanism, uncertainty, actionability, and novelty. P4 is the
   prespecified leading arm taken forward to molecule review; comparative
   insight quality remains an expert-review result rather than an assumed fact.
5. The P4 Top20 union receives the same six-dimension molecule review used in
   the first round. Expert priority plus confirmed purchase or synthesis
   feasibility selects compounds for the next experimental stage.

## Maintained entry points

| Task | Script |
|---|---|
| Candidate-card construction | `scripts/build_candidate_pool.py` |
| Generated-only model cards | `scripts/build_candidate_batch.py` |
| Deterministic 212-part split | `scripts/split_prompt_batch.py` |
| P0-P4 Prompt construction | `scripts/build_experimental_feedback_prompt.py` |
| Provider payloads | `scripts/build_model_payloads.py` |
| Resumable execution | `scripts/run_prompt_sweep.py` |
| Strict validation | `scripts/validate_llm_selection.py` |
| Copy-only repair | `scripts/repair_smiles_copy_selection.py` |
| Usage/cost coverage | `scripts/summarize_llm_usage.py` |
| Nomination/review analysis | `aggregate_full_run_nominees.py`, review helpers |
| Focused regression suite | `tests/test_multimodel_payloads.py` |

## Current verification

```bash
python -m unittest LLM_Virtual_Screening.tests.test_multimodel_payloads
```

The focused offline suite currently contains 79 tests and makes no paid
provider calls.

## Regenerating reports

Report generators produce English. For `analyze_p4_top20_space.py`, use a fresh
`--output-dir` to preserve an existing README, or explicitly pass
`--overwrite-readme` to replace it with the generated English report. The check
runs before any output is changed.

Run `build_consensus_analysis.py` before `build_consensus_addon_figs.py`. The addon
requires the current English report headings and fails before changing outputs
if a required heading is missing or ambiguous. Keep historical reports separately
when rebuilding; rerunning the addon does not duplicate its figure sections.

## Run and publication gate

Do not call a provider until all of the following are restored and approved:

1. ignored local credentials with separate provider labels;
2. approved provider/model registry and smoke test;
3. explicit approval for paid calls.

Keep raw responses, provider caches, secrets, and private blind-review maps out
of ordinary Git. Preserve exact requests, selections, validations, repair
receipts, and accepted manifests for every newly approved campaign.

Only consolidated strict-valid selections, summaries, and provenance manifests
belong under `results/second_round/`. Runtime artifacts remain ignored.
