# DFT-Informed Multi-Model Virtual Screening

This module supports candidate-card preparation, the four feedback conditions
and the Matched no-feedback prompt, provider payloads, strict candidate-ID/SMILES
validation, resumable model execution, usage reporting, and accepted-result
aggregation for lithium-metal electrolyte additive screening.

## Completed campaigns and results

- [Pilot review](results/first_round/expert_review/README.md)
- [Feedback-guided screening and Feedback review](results/second_round/README.md)
- [Pilot and Feedback review comparison](results/comparisons/expert_review/README.md)
- [Mechanism-guided screening](results/third_round/README.md) and its
  [frozen prompt](prompts/li_metal_additive_v009_p6.json)
- [Four-endpoint committee assessment](results/committee/README.md),
  [experimental records](data/experimental/README.md), and
  [computational validation, including the 13-molecule prospective DFT check](data/validation/README.md)

The frozen screening batch comprises 21,131 generated candidate cards with
complete SP/ESP labels in 212 fixed parts. The [paper reproduction guide](../docs/paper_reproduction.md)
maps the accepted results to figures and tables.

## Matched control and feedback conditions

| Prompt | Added context |
|---|---|
| Matched no-feedback prompt | No experimental feedback |
| FP-Positive case only | Positive P031 feedback only |
| FP-Cases only | Positive P031, negative P016, and mixed P034 feedback |
| FP-No hypotheses | FP-Cases only plus human-reviewed transferable insights |
| Feedback prompt | FP-No hypotheses plus 0–3 grounded innovation hypotheses |

All variants use the same target, card fields, scoring contract, and strict
output checks. The protocol sets `temperature=0.5` where the model supports
setting it. Model identities and model-specific settings are recorded in the
[model registry](configs/model_registry.json).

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
| Prepared requests and model payloads | `scripts/build_prompt_payload.py`, `scripts/build_model_payloads.py` |
| Resumable execution | `scripts/run_prompt_sweep.py` |
| Strict validation | `scripts/validate_llm_selection.py` |
| Copy-only repair | `scripts/repair_smiles_copy_selection.py` |
| Token usage | `scripts/summarize_llm_usage.py` |
| Nomination/review analysis | `scripts/aggregate_full_run_nominees.py`, review helpers |
| Focused regression suite | `tests/test_multimodel_payloads.py` |

## Build payloads and run screening

Run the commands from the repository root after installing the repository and
its dependencies. Use the batch JSONL available through the [frozen input
inventory](../docs/hf_release_manifest.csv) or generate a new batch with
`scripts/build_candidate_batch.py` and `scripts/split_prompt_batch.py`.
This example uses one fixed part and the Feedback prompt.

```bash
python LLM_Virtual_Screening/scripts/build_prompt_payload.py \
  --prompt-jsonl LLM_Virtual_Screening/prompts/li_metal_additive_v007_p4.jsonl \
  --candidate-batch-jsonl /path/to/batch.jsonl \
  --output-dir /path/to/requests --output-name feedback.request.json
python LLM_Virtual_Screening/scripts/build_model_payloads.py \
  --request-json /path/to/requests/feedback.request.json \
  --output-dir /path/to/payloads --models gpt
```

These two commands run offline. For live screening, copy the
[route template](configs/provider_routes.example.json) to a local file, set
the endpoint for each selected model, and supply credentials through the named
environment variables. Use `model_id` in a route when the endpoint uses a different
identifier. A configuration-only smoke test verifies the request setup locally.

```bash
python LLM_Virtual_Screening/scripts/run_provider_smoke_tests.py \
  --routes-json /path/to/model-routes.json --models gpt --dry-run
```

Pass the generated per-model request path to the runner. The runner uses the
same batch for strict local validation.

```bash
python LLM_Virtual_Screening/scripts/run_prompt_sweep.py \
  --routes-json /path/to/model-routes.json \
  --request-json /path/to/payloads/gpt/feedback_gpt.request.json \
  --candidate-batch-jsonl /path/to/batch.jsonl
```

The route template omits `temperature` and `top_p` for the official Claude
Messages API, which does not accept the historical settings for Claude Opus 4.8.
Its MiniMax Chat route omits `response_format` and uses the runner's strict
local validation. Routes that support the candidate-bound JSON schema can
retain `response_format`. The published model settings and accepted results
describe the historical runs.

## Current verification

```bash
python -m unittest LLM_Virtual_Screening.tests.test_multimodel_payloads
```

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

[Build the anonymized expert review package](scripts/build_expert_review_package.py) from the review scores.
To apply the missing-score policy in place, run [the export normalizer](scripts/normalize_expert_score_exports.py) on a copy of the paired CSV and HTML score exports.

Report generators produce English. For `analyze_p4_top20_space.py`, use a fresh
`--output-dir` to preserve an existing README, or explicitly pass
`--overwrite-readme` to replace it with the generated English report. The check
runs before any output is changed.

Run `build_consensus_analysis.py` before `build_consensus_addon_figs.py`. The addon
requires the current English report headings and fails before changing outputs
if a required heading is missing or ambiguous. Keep historical reports separately
when rebuilding; rerunning the addon does not duplicate its figure sections.

## Result provenance

The published result directories contain the consolidated selections,
summaries, and provenance manifests. Runtime requests, raw model responses,
retry logs, credentials, and private blind-review maps remain local.
