# Second-round expert review

## Molecule review

The P4 review pool is the deduplicated union of five availability-weighted
model Top20 lists: 74 structures scored on six molecule-level criteria.
Model identity, prompt identity, support count and LLM scores are blinded.
Aggregate results are in `../../comparisons/expert_review/`.

Cards contain CAS RN cross-references, PubChem CID, SMILES, formula, molecular
weight, heavy-atom and F/O/N/S counts, HOMO/LUMO/gap, ESP extrema, dipole and
molecular volume. All 74 candidates have PubChem CID and CAS RN cross-references;
73 are exact structure matches and one is a same-connectivity tautomer
representation. Multiple RN cross-references are displayed together.

## Explanation-quality pilot

Ten candidate-model blocks were sampled independently of LLM scores and P4
expert outcomes. Each block presents one molecule's P1-P4 explanations under
randomized A-D labels. Each card is scored from 1 to 5 on:

1. Evidence grounding: faithful use of supplied structure and DFT evidence.
2. Candidate specificity: molecule-specific reasoning.
3. Mechanistic coherence: internally consistent electrolyte mechanism.
4. Risk/uncertainty calibration: benefits, risks and missing evidence.
5. Experimental actionability: support for a realistic validation experiment.
6. Novelty/hypothesis value: original, plausible and testable insight.

Score anchors are 1 = poor/unsupported, 3 = adequate with material limitations,
and 5 = excellent. P4 innovation text is integrated into the explanation.
Blind mappings are retained privately by the authors.

## Files

| File | Contents |
|---|---|
| `second_round_expert_review.html` | Offline bilingual form with 74 molecule records and 40 explanation cards |
| `second_round_review_sample.xlsx` | Bilingual sample workbook |
| `p4_pubchem_identity.csv` | PubChem CID, structure-match scope and RN cross-references |
| `p4_molecule_review.csv` | Machine-readable blinded molecule table |
| `insight_blind_pilot.csv` | Machine-readable blinded explanation table |

Use anonymous IDs `reviewer1` through `reviewer5` across both rounds. The offline
form accepts those IDs or a blank value. CSV and filled-HTML exports retain the
selected anonymous ID with the score and comment fields.
