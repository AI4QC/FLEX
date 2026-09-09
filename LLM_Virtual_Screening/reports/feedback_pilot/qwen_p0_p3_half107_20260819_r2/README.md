# Qwen P0-P3 diagnostic test summary

## Test setup

- Fixed scope: 107 batches, 10,700 candidates; `qwen3.7-max`, `T=0.5`, thinking
  disabled.
- P0 reuses the first-round historical result; P1-P3 were called for this test.
  P1's 8 failed batches were recovered with the same scientific content plus
  output guardrails.
- This test can compare the candidate changes caused by experimental context. It
  cannot attribute differences in format-failure rate to scientific content,
  because the groups did not start with identical output guardrails.

## The four prompt groups and the unified delivery versions

| Group | Scientific context | What actually ran here | Unified delivery version |
|---|---|---|---|
| P0 | no experimental feedback | frozen v006 | `prompts/li_metal_additive_v007_p0_delivery.jsonl` |
| P1 | positive B031 only | original + 8 batches recovered with hardening | `prompts/li_metal_additive_v007_p1_delivery.jsonl` |
| P2 | B031 positive, B016 negative, B034 mixed | original + retry / one controlled copy repair | `prompts/li_metal_additive_v007_p2_delivery.jsonl` |
| P3 | P2 + manual cross-case insight | already hardened | `prompts/li_metal_additive_v007_p3_delivery.jsonl` |

All four delivery versions add the same non-scientific output guardrails: select
only IDs from the current batch; copy ID and SMILES as a pair from the same card;
check for consecutive ranks, required fields and field spelling; keep the
rationale short. The feedback cases keep only the B numbers and the exact
`reference_smiles`, so a global candidate ID cannot leak into another batch. None
of these changes touch the scoring rules, the experimental facts or the
scientific insight.

## Selection results

| Group | Usable batches | Selections | Valid candidates | Top20 overlap with P0 |
|---|---:|---:|---:|---:|
| P0 | 107/107 | 1,442 | 1,324 | 20/20 |
| P1 | 107/107 | 1,437 | 1,324 | 7/20 |
| P2 | 107/107 | 1,451 | 1,322 | 13/20 |
| P3 | 107/107 | 1,429 | 1,315 | 11/20 |

Experimental feedback changed the selected set, the scores, the rationales and
the risk judgements substantially. P1 keeps only 7 of P0's Top20, which shows
that feeding positive examples alone reorders the candidates noticeably. P2
separates positive, negative and mixed cases most directly. P3's manual insight
shifted the ranking further, but not always in agreement with the
candidate-specific experimental result.

## How the LLM output changed for the three experimental molecules

| Molecule | P0 | P1 | P2 | P3 | Reading |
|---|---|---|---|---|---|
| B031 / VS_C12810 | 92, #1 | 92, #1 | 92, #1 | 92, #1 | positive feedback strengthened the rationale, but the score was already near saturation |
| B016 / VS_C17346 | 83, #5 | 85, #3 | 55, #13, control | 82, #4 | P2 responds to the negative feedback correctly; P3 flags the risk yet raises the score again - the manual insight dilutes the direct negative evidence |
| B034 / VS_C00882 | not selected | not selected | 68, #12, low | not selected | P2 recognises "improved locally, not improved in the full cell" as a low-priority mixed case |

So **P2 currently reflects candidate-specific good/bad/mixed feedback most
faithfully**. P3 must not be treated as scientifically better merely because its
output is more stable; P3's cross-case insight should act as a weak prior, with
an explicit rule that it *must not override candidate-specific negative
evidence*.

## Outputs and cost accounting

- `summary.json`: protocol, stability, selection and token totals.
- `experimental_anchor_evolution.csv`: score, rationale and risk changes for the
  three molecules.
- `top20_shared107.csv`: the four groups' Top20 with the LLM rationale and risk.
- `selection_summary_shared107.csv`, `pairwise_overlap.csv`: set changes.
- `report.html`: the same content in a browsable form.

P1 used roughly 5,500,399 tokens in total and P3 roughly 5,261,046, with zero
reasoning tokens in both. P2's streamed response files did not retain the
interface `usage` metadata, so its token count is unavailable; the zero in the
report means "not recorded", not zero consumption. The cost is driven mainly by
100 candidate cards per batch plus 12-20 structured selection rationales.

## Boundary of the conclusion

This test shows that experimental feedback changes Qwen's selections, scores,
rationales and risk judgements, and it confirms that unified output guardrails
are necessary. It does not show that any prompt predicts electrochemistry
better. Which is better still has to be settled by blinded review, procurement
and prospective experiments on the next set of candidates.
