# DFT-Informed Multi-Model Virtual Screening

This module supports candidate-card preparation, paired P0-P4
Prompt/context variants, provider payloads, strict candidate-ID/SMILES
validation, resumable model execution, usage reporting, and accepted-result
aggregation for lithium-metal electrolyte additive screening.

## Paper data

The P1-P4 five-model campaign, molecule-level expert review, four-endpoint
committee assessment, P5 screening and 13-molecule prospective DFT check are
complete. Data are in `results/second_round/`, `results/committee/`,
`results/third_round/`, `data/experimental/` and `data/validation/`.
The candidate set contains 21,131 generated-molecule cards split into 212 parts.
Paper P5 uses `prompts/li_metal_additive_v009_p6.json`; the filename retains the
P6 identifier. See `../docs/paper_reproduction.md` for figure-to-data mappings
and reproduction commands.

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
   experimentally prioritized subset. Experimental outcomes are recorded for
   each tested candidate.
3. The second round evaluates P1-P4 Prompt/context arms over the same frozen
   candidate cards. Every arm uses the same Top200 availability pass and Top20
   rule, so molecular-space and consensus comparisons follow one protocol.
4. Blinded matched P1-P4 explanations are scored separately for evidence,
   specificity, mechanism, uncertainty, actionability, and novelty. P4 is the
   prespecified leading arm taken forward to molecule review.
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

## Offline validation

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
if a required heading is missing or ambiguous.

## Provider execution and data distribution

Provider requests require local credentials and a provider/model registry, and
incur provider charges. Configure these inputs before using
`scripts/run_prompt_sweep.py`.

`results/second_round/` contains strict-valid selections, summaries and
provenance manifests. Runtime caches and credentials remain outside Git.
Accepted raw model responses are distributed through
[AI4QC/FLEX-Literature](https://huggingface.co/datasets/AI4QC/FLEX-Literature).
The dataset is private and requires access.
