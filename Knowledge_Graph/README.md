# Knowledge Graph

Turns the free-text structure-property statements from `Literature_Mining/insight_mining/`
into a **directed** concept-property graph with paper-counted edges: not that two
terms co-occur, but that the literature says one *raises* or *lowers* the other.

Current build: **89 concepts** in the vocabulary, **69** of them reaching the graph,
**10 properties**, **167 edges** over 12,821 statements from 4,228 electrolyte-relevant
records.

## Scope

The build reads only records the mining stage marked `is_electrolyte_relevant`
(4,228 of 6,321), which is the same filter the Webapp insight ingest applies. The
statement count then lands on 12,821, exactly what that ingest reports, so the two
views of the corpus agree by construction — a later mismatch means a bug rather
than two different scopes.

## Why concepts and not normalized strings

The obvious approach — clean up the `structural_feature` strings until duplicates
merge — does not work here, and the numbers say so before any code is written. The
extracted values are phrases, not terms: *"thiophene units in anchoring ligand"*.
Lowercasing, stripping punctuation and parentheticals, and folding whitespace takes
12,042 distinct strings to 11,020, and **95% of those still appear exactly once**.
There is nothing to merge.

The words inside the phrases are tractable. So the graph recognizes concepts
*inside* phrases and lets one phrase carry several; 71% of statements carry at
least one.

## How the vocabulary is chosen

Four filters, in the order they apply. The first is statistical; the rest exist
because the first cannot see what they see.

**Document frequency** separates the two failure modes without hand-listing terms.
The band keeps words appearing in 0.5%–4% of statements — here 64 to 512:

| | problem | dropped |
|---|---|---|
| too common | connects to everything, carries no information | `structure` (1,425 statements), `electrolyte` (984), `anion` (869), `group` (822), `solvent` (796), `concentration` (606), `salt` (556) |
| too rare | cannot support an edge | 4,073 words below the floor |

**Plural folding**, on the corpus's own evidence. `chain` and `chains` were two
nodes for one idea with the weight split between them, 65 papers and 3. A plural
folds onto its singular only when that singular already occurs on its own —
stripping a trailing `s` by rule is how you get `ga` from `gas` and `analysi` from
`analysis`, and a mangled stem that clears the frequency band becomes a concept
nobody can recognize. 325 plurals fold.

**Grammar words**, listed by hand. `based` sits at the same document frequency as
`diluent`, so no threshold separates them — the distinction is grammatical, not
distributional, and the list has to be written out.

**Domain calls**, likewise listed. Two kinds:

- *Unqualified variables* are held out: `content`, `ratio`, `degree`, `size`,
  `length`, `thickness`, `composition`, `matrix`, `surface`, `bond`, `boundary`,
  `pair` and others. Each names something real only once qualified — `content` is
  fluorine content, `length` is alkyl-chain length — so a bare node says only that
  a paper mentioned a quantity. A node that looks meaningful and is not costs more
  than a missing one. The phrase each should return as is recorded beside the list
  in `src/vocabulary.py`.
- *`salt` is whitelisted* past the too-common ceiling. It appears in 556 statements
  against a ceiling of 512, and that frequency reflects how central salt is to an
  electrolyte rather than a failure to discriminate. Whitelisting by name rather
  than raising the ceiling, which would also restore `structure` at 1,425.

Both lists came from a domain reviewer, not from the code. `solvent`, `anion` and
`concentration` are equally central and stay out on the same call: they belong as
entity classes or qualified phrases, not as bare unigrams.

Synonym folding is limited to pure notation — `radial distribution function` → `rdf`,
`solid electrolyte interphase` → `sei` — where the two spellings denote the same
quantity by definition. `cosolvent` versus `co-solvent` is a chemistry judgement,
not a string operation, so it is left alone and reported.

## Edge direction, and the two traps in it

An edge is one or more papers asserting that a concept bears on a property, with a
direction read from the wording. 102 of 167 edges are `unclear`, which is the honest
answer for hedged prose rather than a gap to fill — inferring a direction the paper
did not state would manufacture a result. Every edge carries its raise and lower
tallies so a reader can see how split the evidence was.

**Negated properties invert the verb.** Reading the verb alone produced
`fluorination → flammability: raises` across 40 papers, the opposite of what
fluorination is used for: the source says *"increases … non-flammability"*. The
literature is full of `non-flammability`, `non-solvating`, `non-aqueous`. Negation
is now detected per property, and `non-flammability` folds onto `flammability` with
the sign flipped rather than standing as a second node carrying the same finding
backwards. The edge now reads `lowers (+0/-22)`.

**A verb binds to its clause, not to the sentence.** *"enables nonflammability,
reduces ESP/polarity"* has `reduces` governing polarity, but read whole-sentence it
became flammability's verb, and the negation flip then turned it into diluents
*raising* flammability across four papers — the opposite of what all fifteen of
those statements say. Whole-sentence reading also discarded plain claims:
*"increases oxidation stability, reduces flammability"* asserts both a raise and a
drop, so a sentence-level test saw a contradiction and returned nothing.

Direction is now read clause by clause and only from clauses naming the property. A
verbless clause inherits forward, because a conjunction shares its verb; inheritance
stops at a clause with a verb of its own, including `maintain`/`preserve`/`enable`,
which assert the property held steady rather than leaving a gap to fill from next
door. Tests guard both traps.

The heaviest edges:

| | | papers | direction |
|---|---|--:|---|
| `diluent` | `viscosity` | 60 | lowers (+2/-50) |
| `chain` | `viscosity` | 49 | unclear (+18/-17) |
| `fluorination` | `flammability` | 40 | lowers (+0/-22) |
| `ether` | `viscosity` | 38 | lowers (+6/-22) |
| `salt` | `viscosity` | 36 | raises (+23/-4) |

## Running it

```bash
python Knowledge_Graph/scripts/build_graph.py
```

Deterministic — same input, byte-identical output. Writes
`outputs/concept_property_graph.json` with the edges, the kept vocabulary, the
thresholds, and what each threshold dropped, so the cut is auditable rather than
implicit. The artifact is derived, so it is **built where it is used** rather than
committed; `Webapp/backend/scripts/ingest_concepts.py` loads it into the API.

```bash
python -m pytest Knowledge_Graph/tests -q
```

## What this is not

Edge weight is a count of papers that asserted the association. It is **literature
usage, not physics**: an edge says researchers writing about this concept wrote
about that property in that direction, not that one causes the other.
`docs/workflow_claim_boundaries.md` applies here as it does elsewhere.

**Multi-word properties are not matched, and this is the largest gap.** Property
terms come from `performance_targets` as single words appearing in at least 20
papers, which yields 11 terms and 10 that reach an edge — `viscosity`,
`flammability`, `volatility` and the like. Meanwhile `ionic conductivity` is named
**2,419 times, the most common performance target in the corpus**, and is invisible
to the matcher. 95 property terms are single words; **4,110 are not**. So the graph
currently answers *what changes viscosity and flammability* and cannot answer *what
changes ionic conductivity*. Closing this needs a phrase matcher over normalized
n-grams, with the same clause-scoped direction reading applied to multi-word
properties; that pass also earns back the unqualified concepts held out above.
