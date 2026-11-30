# Feedback-Guided Screening Results

Status: **screening, availability ranking, and expert molecule review complete**.

The frozen five-model campaign contains 212 strict-valid parts for each of the
four feedback conditions.
For every model and Prompt, eligible nominations are ranked by `0.70 × LLM
score + 0.20 × normalized rank × 100 + 0.10 × confidence × 100`. Commercial
evidence is annotated for the Top200, and final Top20 selection uses 90% of that
model-rank score plus 10% availability score. The same rule is applied to all
four feedback conditions and matches the Pilot screening selection protocol.

```text
second_round/
|-- rankings/       # 20 candidates per model and Prompt
|-- consensus/      # five-model Top20 unions and >=3/5 consensus
|-- comparisons/    # feedback-condition membership and comparison with Pilot screening
|-- expert_review/  # Feedback review materials and completed expert results
|-- figures/        # prompt-space and screening comparison figures + source data
|-- availability.csv # commercial evidence for the shared Top200 union
|-- summary.json
`-- manifest.json
```

| Feedback condition | Top20 union size | Consensus size (≥3/5 models) |
|---|---:|---:|
| FP-Positive case only | 78 | 4 |
| FP-Cases only | 78 | 6 |
| FP-No hypotheses | 73 | 6 |
| Feedback prompt | 74 | 7 |

The Pilot screening comparison uses the seven available consensus identities
and vote counts. The per-model Pilot screening Top20 lists remain missing.
The [naming map](../../../data/naming_map.csv) links the published labels to
original identifiers in the result files. In the archived
[Feedback review documentation](expert_review/README.md), the molecule review
pool comes from the Feedback prompt (P4), and P1-P4 are the four feedback
conditions listed above. The source forms retain their original blind labels.

Automated availability scores require supplier/catalog evidence: 3 indicates
one supplier route or a PubChem vendor listing, and 4 indicates at least two
recognized supplier routes. A score of 5 is reserved for manual confirmation
of direct purchase. These annotations do not assert current stock, price,
purity, lead time, or shipping feasibility.

Raw provider responses, request payloads, validation scratch files, retry logs,
credentials, and future blind-ID maps remain outside this directory.

Completed aggregate scores, ranked candidates, and review figures are available
under `../comparisons/expert_review/`.
