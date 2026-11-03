# First-round reference

## Screening protocol

- Baseline prompt: `li_metal_additive_v006`.
- Five models evaluated the same 212 fixed parts at `T=0.5`.
- Eligible nominations were ranked by `0.70 × LLM score + 0.20 × normalized rank × 100 + 0.10 × confidence × 100`. Commercial evidence was annotated for each model's Top200; final ranking used 90% model-rank score and 10% availability score.
- The deduplicated union of five model Top20 lists contains 75 blinded candidates from 100 model rows.
- Seven candidates have support from at least three of the five Top20 lists.
- B034, B016 and B031 each entered the union from one model Top20 list and became candidate-specific feedback anchors.

## Expert review

Five equally weighted reviewers use IDs `reviewer1` through `reviewer5`.
Missing scores are assigned `1`; missing decisions are assigned `uncertain`.
The ordered expert Top10 is B034, B016, B031, B013, B021, B073, B060, B061,
B052 and B040. Expert scores determine the experimentally prioritised subset.
Availability scores summarize supplier/catalog evidence at the recorded time.

## Files

`results/first_round/expert_review/` contains five reviewer score tables, the
combined Webapp table and comment translations.
`data/first_round_reference/first_round_pubchem_identity.csv` contains PubChem
CID/CAS identity records for the 75 cards. Missing raw model outputs are marked
missing in the source records.
