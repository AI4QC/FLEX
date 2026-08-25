# First-Round Reference

## Historical protocol

- Baseline Prompt: `li_metal_additive_v006`.
- Five models evaluated the same 212 fixed parts at `T=0.5`.
- The review union is the deduplicated union of five model Top20 lists: 100
  model rows became 75 blind candidates.
- The Top20 intersection is support from at least 3/5 model Top20 lists; seven
  candidates met this rule.
- B034, B016, and B031 each entered the union from one model Top20 and later
  served as candidate-specific feedback anchors.

## Expert review

Five equal reviewers are used: `gh`, `lxj`, `why`, `yhx`, and `zlw`. Missing
scores are `1`; missing decisions are `uncertain`.

Historical ordered Top10: B034, B016, B031, B013, B021, B073, B060, B061,
B052, and B040.

## Pending restoration

Insert the supplied five score tables and their provenance here after file-level
validation. Missing first-round raw model output must remain labelled missing.
