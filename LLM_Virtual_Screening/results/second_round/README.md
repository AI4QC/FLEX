# Second-Round Results

Status: **screening and pre-review analysis complete; expert scoring in progress**.

The frozen five-model P1-P4 campaign contains 212 strict-valid parts per arm.
Global model Top20 lists use eligible additive nominations ranked by calibrated
0-100 score, normalized local rank, confidence, then candidate ID.

```text
second_round/
|-- rankings/       # 20 candidates per model and Prompt
|-- consensus/      # five-model Top20 unions and >=3/5 consensus
|-- comparisons/    # P1-P4 membership and bounded first-round comparison
|-- expert_review/  # P4 review pool and blank blinded review materials
|-- figures/        # prompt-space and cross-round figures + source data
|-- summary.json
`-- manifest.json
```

Current union sizes are P1=81, P2=75, P3=76, and P4=75. Their >=3/5
consensus sizes are 3, 7, 4, and 7. The first-round comparison is intentionally
limited to the seven user-supplied consensus identities and vote counts; missing
per-model first-round Top20 lists are not reconstructed.

Raw provider responses, request payloads, validation scratch files, retry logs,
credentials, and future blind-ID maps remain outside this directory.

The included bilingual HTML/XLSX/CSV review materials are blank blinded forms.
Expert scores, agreement statistics, final candidate priorities, and the P1-P4
insight radar/comparison panels will be added only after review is complete.
