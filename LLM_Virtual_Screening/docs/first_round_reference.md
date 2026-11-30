# First-Round Reference

## Historical protocol

- Baseline Prompt: `li_metal_additive_v006`.
- Five models evaluated the same 212 fixed parts at `T=0.5`.
- Each model's eligible nominations were ranked by `0.70 × LLM score + 0.20 ×
  normalized rank × 100 + 0.10 × confidence × 100`. Commercial evidence was
  annotated for its Top200, and the final score used 90% model-rank score plus
  10% availability score.
- The review union is the deduplicated union of the resulting five model Top20
  lists: 100 model rows became 75 blind candidates.
- The Top20 intersection is support from at least 3/5 model Top20 lists; seven
  candidates met this rule.
- B034, B016, and B031 each entered the union from one model Top20 and later
  served as candidate-specific feedback anchors.

## Expert review

Five equal reviewers are used: `reviewer1`, `reviewer2`, `reviewer3`, `reviewer4`, and `reviewer5`. Missing
scores are `1`; missing decisions are `uncertain`.

Historical ordered Top10: B034, B016, B031, B013, B021, B073, B060, B061,
B052, and B040.

Expert scores determine the experimentally prioritized subset. Automated
supplier/catalog evidence supports ranking but does not assert live stock,
price, purity, lead time, or import feasibility.

## Archived review data

The five validated score tables and combined Webapp import are stored under
`results/first_round/expert_review/`. The frozen 75-card PubChem CID/CAS
audit is stored in `data/first_round_reference/first_round_pubchem_identity.csv`.
Missing first-round raw model output remains labelled missing.
