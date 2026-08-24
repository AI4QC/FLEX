# Knowledge Graph

Turns the free-text structure-property statements from `Literature_Mining/insight_mining/`
into a concept-property graph with paper-counted edges.

## Why concepts and not normalized strings

The obvious approach — clean up the `structural_feature` strings until duplicates
merge — does not work here, and the numbers say so before any code is written.
The extracted values are phrases, not terms: *"thiophene units in anchoring
ligand"*. Lowercasing, stripping punctuation and parentheticals, and folding
whitespace takes 12,270 distinct strings to 11,257, and **95% of those still
appear exactly once**. There is nothing to merge.

The words inside the phrases are tractable. 4,607 distinct words, and a band of
them are real chemical concepts that recur across papers. So the graph recognizes
concepts *inside* phrases and lets one phrase carry several.

## How the vocabulary is chosen

By document frequency, which separates the two failure modes without anyone
hand-listing terms:

| | problem | example |
|---|---|---|
| too common | connects to everything, carries no information | `structure` (10.9% of statements), `electrolyte` (7.3%) |
| too rare | cannot support an edge | 4,470 words below the floor |

The default band keeps words in 0.5%–4% of statements: **131 concepts**, covering
86% of statements. `fec`, `fluorination`, `sei`, `solvation`, `carbonate`, `ether`
all land inside it.

Synonym folding is limited to pure notation — `radial distribution function` → `rdf`,
`solid electrolyte interphase` → `sei` — where the two spellings denote the same
quantity by definition. `cosolvent` versus `co-solvent` is a chemistry judgement,
not a string operation, so it is left alone and reported.

## Edge direction, and the trap in it

An edge is one paper asserting that a concept bears on a property. Direction is
read from the effect clause when the wording is plain, and left `unclear`
otherwise rather than guessed — 231 of 295 edges are unclear, which is the honest
answer for hedged prose.

One case is worth knowing about. Reading the verb alone produced
**`fluorination → flammability: raises` across 40 papers**, the opposite of what
fluorination is used for. The source text says *"increases … non-flammability"* —
the property is negated, so the verb inverts. The literature is full of
`non-flammability`, `non-solvating`, `non-aqueous`. Direction is now resolved per
property, with negation detected, and the edge reads `lowers (+1/-13)`. A test
guards it.

## Running it

```bash
python Knowledge_Graph/scripts/build_graph.py
```

Deterministic — same input, byte-identical output. Writes
`outputs/concept_property_graph.json` with the edges, the kept vocabulary, the
thresholds, and what each threshold dropped, so the cut is auditable rather than
implicit.

```bash
python -m pytest Knowledge_Graph/tests -q
```

## What this is not

Edge weight is a count of papers that asserted the association. It is **literature
usage, not physics**: an edge says researchers writing about this concept wrote
about that property, not that one causes the other. `docs/workflow_claim_boundaries.md`
applies here as it does elsewhere.

Multi-word properties are not matched. Reliable phrase matching inside free text
needs more than substring search, so only single-word property terms appearing in
at least 20 papers are used — 11 of them.
