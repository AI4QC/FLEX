# P0-P4 Prompt Reconciliation

## Result

The user-supplied P0-P3 delivery files and the reconstructed P0-P3 files have
identical scientific instructions, feedback cases, scoring rules, output
schema, and run parameters. The maintained files add four common engineering
checks learned from the pilot runs:

1. return 12-20 unique current-batch candidates with unique ranks;
2. never emit diagnostic, duplicate-check, invented, or out-of-batch IDs;
3. use the exact required field names, especially `llm_score_0to100`;
4. return a non-empty `risk_flags` array, using `["none"]` only when applicable.

These checks affect output validity only; they do not change chemical scoring
or the P0-P4 comparison.

| Arm | Scientific context added relative to P0 |
|---|---|
| P0 | none; second-round baseline |
| P1 | positive B031 experimental case |
| P2 | P1 plus negative B016 and mixed B034 cases |
| P3 | P2 plus five human-reviewed transferable insights |
| P4 | P3 plus an optional 0-3 grounded innovation-hypothesis output |

All five use `model=null` (registry injection), `temperature=0.5`, `top_p=1`,
`max_tokens=12000`, JSON-object output, and Prompt-level thinking disabled.
Provider-specific approved reasoning settings remain runtime configuration.

The uploaded originals remain unchanged under `prompts/upload/`. Formal runs
should use the maintained `prompts/li_metal_additive_v007_p0.jsonl` through
`p4.jsonl` files.
