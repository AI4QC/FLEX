# Expert Review Design

Status: **molecule review complete**. Blank blinded source forms remain in this
directory, and aggregate results are reported under
`../../comparisons/expert_review/`.

## Molecule review

The P4 review pool is the union of five availability-weighted model Top20 lists.
Reviewers score the 74 structures using the historical six molecule-level
criteria. Model identity,
Prompt identity, support count, and LLM scores are excluded from the review file.
The review cards show the same identity and descriptor context used in the
first round: CAS RN when uniquely recorded by PubChem, PubChem CID, SMILES,
formula, MW/heavy-atom and F/O/N/S counts, HOMO/LUMO/gap, ESP extrema, dipole,
and molecular volume. Compounds without a PubChem RN cross-reference are marked
as not available in PubChem rather than given an inferred identifier; multiple
RN cross-references are shown together rather than reduced arbitrarily. All 74
candidates have a PubChem CID and CAS RN cross-reference. Seventy-three are
exact structure matches and one is a same-connectivity tautomer representation.

## Insight-quality pilot

The pilot contains ten candidate-model blocks sampled without using scores or
P4 expert outcomes. Each block presents the same molecule's P1-P4 explanations
under randomized A-D labels. Reviewers score every card from 1 to 5:

1. **Evidence grounding** evaluates whether the explanation uses the supplied structure and DFT results faithfully.
2. **Candidate specificity** evaluates whether the explanation addresses the molecule's specific characteristics.
3. **Mechanistic coherence** evaluates how clearly and consistently the explanation describes an electrolyte mechanism.
4. **Risk and uncertainty calibration** evaluates how well the explanation weighs benefits, risks, and missing evidence.
5. **Experimental actionability** evaluates whether the explanation supports a realistic validation experiment.
6. **Novelty and hypothesis value** evaluates whether the insight is original, plausible, and testable.

Score anchors: 1 = poor/unsupported, 3 = adequate with material limitations,
5 = excellent. P4 innovation text is integrated into the explanation without
identifying it as a separate field. The local blind map is not published.

## Reviewer files

- `second_round_review_sample.xlsx` contains the audit sample and scoring layout.
- `p4_pubchem_identity.csv` records the PubChem CID, structure-match scope, and
  PubChem RN cross-reference used by the molecule cards.
- `p4_molecule_review.csv` and `insight_blind_pilot.csv` provide the machine-readable blinded source tables.

From the repository root, generate an offline form with all 74 molecule records
and 40 insight cards using
`python -m LLM_Virtual_Screening.scripts.build_second_round_review_html`.
The default output is `LLM_Virtual_Screening/.local/expert_review/second_round_expert_review.html`.
Use `--output` to choose another path.

Use the same anonymous IDs, `reviewer1` through `reviewer5`, in both rounds.
The offline form accepts only those IDs or a blank value. A blank source form
does not imply a reviewer assignment. CSV and filled-HTML exports retain the
selected anonymous ID; existing score and comment fields are preserved.
