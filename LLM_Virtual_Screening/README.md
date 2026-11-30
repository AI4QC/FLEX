# DFT-Informed Multi-Model Virtual Screening

This module supports candidate-card preparation, the four feedback conditions
and the Matched no-feedback prompt, provider payloads, strict candidate-ID/SMILES
validation, resumable model execution, usage reporting, and accepted-result
aggregation for lithium-metal electrolyte additive screening.

## Evidence and run status

- Source code, schemas, configs, and tests were rebuilt from exact Codex session
  file content and chronological patches.
- The five-model campaign across the four feedback conditions and the Feedback
  review are complete. See `STATUS.md` and `results/`.
- The v004 candidate cards were rebuilt byte-for-byte: both CSV and JSONL
  SHA256 values match the historical manifest. The generated-only 21,131-card
  batch and deterministic 212-part split were also restored.
- The delivered Matched no-feedback prompt and first three feedback conditions
  match the reconstructed scientific text. The maintained copies add four
  common output-reliability checks. The Feedback prompt was reconstructed from
  the historical builder, feedback config, schema, and tests.

## Paper closeout data

The four-endpoint committee assessment, Mechanism-guided prompt screening, and
13-molecule prospective DFT check are complete. Curated numerical records are in
`results/committee/`, `results/third_round/`, `data/experimental/`, and
`data/validation/`. The frozen Mechanism-guided prompt is
`prompts/li_metal_additive_v009_p6.json`.
See `../docs/paper_reproduction.md` for the figure-to-data mapping.

## Matched control and feedback conditions

| Prompt | Added context |
|---|---|
| Matched no-feedback prompt | No experimental feedback |
| FP-Positive case only | Positive P031 feedback only |
| FP-Cases only | Positive P031, negative P016, and mixed P034 feedback |
| FP-No hypotheses | FP-Cases only plus human-reviewed transferable insights |
| Feedback prompt | FP-No hypotheses plus 0–3 grounded innovation hypotheses |

All variants retain the same target, card fields, scoring contract,
`temperature=0.5`, and strict output checks. Provider model IDs are injected by
the model registry, not hardcoded in the Prompt.

## Pilot screening and review

The Pilot prompt used five models over 212 fixed parts. Five model Top20 lists
were selected after a common Top200 commercial-evidence pass using 90% model
rank and 10% availability, then deduplicated into a 75-candidate blind-review
union. The project-specific Top20 intersection is support from at least 3/5
lists. The five equal reviewers are `reviewer1` through `reviewer5`;
missing scores normalize to `1` and missing decisions to `uncertain`. See the
[Pilot screening and review reference](docs/first_round_reference.md).

## Iterative expert and experimental loop

1. With the Pilot prompt, five models rank eligible candidates. Each model's
   Top200 receives the common commercial-evidence annotation and 90/10
   re-ranking before its Top20 enters the blinded Pilot review pool.
2. Expert scores and confirmed procurement/synthesis feasibility determine the
   experimentally prioritized subset. Experimental outcomes are retained as
   candidate-specific evidence rather than generalized automatically.
3. Feedback-guided screening evaluates the four feedback conditions over the
   same frozen candidate cards. Every condition uses the same Top200 availability
   pass and Top20 rule, so molecular-space and consensus comparisons follow one
   protocol.
4. Matched explanations from the four conditions are scored blind for evidence,
   specificity, mechanism, uncertainty, actionability, and novelty. The Feedback
   prompt is the prespecified condition taken forward to molecule review.
   Comparative insight quality is an expert-review outcome.
5. The Feedback prompt Top20 union enters Feedback review, using the same six
   scoring dimensions as Pilot review. Expert priority plus confirmed purchase
   or synthesis feasibility selects compounds for the next experimental stage.

## Maintained entry points

| Task | Script |
|---|---|
| Candidate-card construction | `scripts/build_candidate_pool.py` |
| Generated-only model cards | `scripts/build_candidate_batch.py` |
| Deterministic 212-part split | `scripts/split_prompt_batch.py` |
| Matched no-feedback and feedback prompt construction | `scripts/build_experimental_feedback_prompt.py` |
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

## Reading archived records

The [naming map](../data/naming_map.csv) links published names to original
identifiers used in archived prompt plans, campaign reports, and source tables.
The [historical Pilot reference](docs/first_round_reference.md) uses `v006`
for the Pilot prompt and B-prefixed candidate IDs for the Pilot pool. In the
formal feedback comparison, `P0` identifies the Matched no-feedback prompt.
The historical [Qwen diagnostic](reports/feedback_pilot/qwen_p0_p3_half107_20260819_r2/README.md)
used its `P0` baseline to report reused Pilot prompt results. In that report,
`P1`, `P2`, and `P3` refer to FP-Positive case only, FP-Cases only, and
FP-No hypotheses, respectively.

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
