# Second-Round Results

Status: **screening and pre-review analysis complete; expert scoring in progress**.

The frozen five-model P1-P4 campaign contains 212 strict-valid parts per arm.
For every model and Prompt, eligible nominations are ranked by `0.70 × LLM
score + 0.20 × normalized rank × 100 + 0.10 × confidence × 100`. Commercial
evidence is annotated for the Top200, and final Top20 selection uses 90% of that
model-rank score plus 10% availability score. The same rule is applied to all
P1-P4 arms and matches the first-round selection protocol.

```text
second_round/
|-- rankings/       # 20 candidates per model and Prompt
|-- consensus/      # five-model Top20 unions and >=3/5 consensus
|-- comparisons/    # P1-P4 membership and bounded first-round comparison
|-- expert_review/  # P4 review pool and blank blinded review materials
|-- figures/        # prompt-space and cross-round figures + source data
|-- availability.csv # commercial evidence for the shared Top200 union
|-- summary.json
`-- manifest.json
```

Current union sizes are P1=78, P2=78, P3=73, and P4=74. Their >=3/5
consensus sizes are 4, 6, 6, and 7. The first-round comparison is intentionally
limited to the seven user-supplied consensus identities and vote counts; missing
per-model first-round Top20 lists are not reconstructed.

Automated availability scores require supplier/catalog evidence: 3 indicates
one supplier route or a PubChem vendor listing, and 4 indicates at least two
recognized supplier routes. A score of 5 is reserved for manual confirmation
of direct purchase. These annotations do not assert current stock, price,
purity, lead time, or shipping feasibility.

Raw provider responses, request payloads, validation scratch files, retry logs,
credentials, and future blind-ID maps remain outside this directory.

The included bilingual HTML/XLSX/CSV review materials are blank blinded forms.
Expert scores, agreement statistics, final candidate priorities, and the P1-P4
insight radar/comparison panels will be added only after review is complete.
