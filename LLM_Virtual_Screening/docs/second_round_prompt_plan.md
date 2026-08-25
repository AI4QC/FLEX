# Second-Round P0-P4 Prompt Plan

## Controlled comparison

All variants use the same candidate cards, fixed part order, target, scoring
fields, temperature, and strict output validation. Tested reference molecules
are calibration context and are not automatically ranked in the next round.

| Variant | Added context | Purpose |
|---|---|---|
| P0 | No experimental feedback | Paired second-round baseline |
| P1 | Positive B031 feedback only | Test positive-only memory steering |
| P2 | B031 positive, B016 negative, B034 mixed | Test balanced outcome calibration |
| P3 | P2 plus five human-reviewed insights | Test expert abstraction transfer |
| P4 | P3 plus 0-3 grounded innovation hypotheses | Test constrained novelty |

## P3/P4 human insights

1. Local Li-metal improvement need not transfer to full-cell benefit.
2. Plausible film formation can still cause irreversible loss, unstable
   interfaces, narrowed voltage window, or high-current fluctuation.
3. Effects depend on concentration and endpoint; compare Li/Cu, Li/Li, and
   full-cell evidence.
4. Positive, negative, and mixed examples jointly constrain overgeneralization.
5. Structural similarity supports priority/risk reasoning, not transfer of
   measured performance.

## Analysis contract

- Compare membership, score, rationale, evidence, and risk relative to P0.
- Report each model's Top20 and the five-model Top20 union.
- Report the >=3/5 Top20 intersection separately.
- Evaluate innovation for grounding, novelty, testability, and explicit failure
  risk; hypothesis count is not a quality score.

P0-P3 have been checked against the user's delivery backups; their scientific
text matches. Maintained P0-P4 files share the same output-validity guards. P4
is reconstructed from exact builder/config/schema/test session evidence. No
Prompt is electrochemically superior without new blinded experiments.
