# Preliminary generation design

This design note describes the early 680-molecule analysis and its three
initial strategy categories. The completed protocol expanded the 822-molecule
seed library over ten stages. See the
[generation guide](../../Molecular_Space_Generation/README.md) for the
published counts, output manifests and current commands.

## 1. Design basis

- Literature molecule mining is complete, and produced the cleaned seed library
  the space analysis runs on.
- The space-definition module `Molecular_Space_Definition/` is complete. Its main
  analysis set is `680` neutral, single-component, RDKit-parseable molecules.
- The conclusions that matter most from the space analysis are settled:
  - `SMILES Transformer` is the primary space.
  - `GROVER` is the graph-space cross-check.
  - `ECFP / Morgan` is the conservative structural baseline.

## 2. Goal of the generation stage

The next stage is not indiscriminate expansion. It is generation driven by the
space analysis.

The goals:

1. Give the LLM the SMILES rules and rewriting rules for electrolyte-like
   molecules *before* generating anything.
2. Design three generation strategies with different objective functions, based
   on the space results.
3. Reach `20000+` deduplicated candidates through post-filtering, mapping back
   into the spaces, and multi-objective selection.
4. Hand the DFT, MD and active-learning stages a candidate library with a clear
   structure and a strategy that can be explained.

## 3. Structure of the generation module

`Molecular_Space_Generation/` runs in four stages:

1. `context`
   - reads `analysis_dataset.csv`
   - reads the cluster summaries, representative molecules and method comparison
   - writes machine-readable context
2. `generate`
   - builds the prompts for each strategy
   - calls the LLM or the local template backend to produce raw candidates
3. `select`
   - RDKit filtering, deduplication, mapping back into the spaces, and
     multi-objective scoring
   - writes the final candidate table
4. `report`
   - writes the strategy quotas, space coverage and selection summary

Main entry point:

```bash
python Molecular_Space_Generation/run_generation.py --stage all
```

## 4. How the rules are injected

Two layers: a rulebook up front, and post-filtering afterwards.

### 4.1 The rulebook given to the LLM

Rulebook file:

- `Molecular_Space_Generation/docs/electrolyte_smiles_rulebook.md`

The rules are not about SMILES syntax as such. They are about how
electrolyte-like molecules are written and modified:

- Single molecules only: closed-shell, neutral.
- No salts, metals, radicals, multiple fragments, isotope labels or placeholder
  atoms.
- Rewrite locally around the electrolyte families already present, rather than
  generating divergently.
- Every output carries a short design rationale.
- Output must follow a fixed JSON schema.

### 4.2 Post-filtering

Post-filtering no longer relies on a simple fixed element whitelist. Its main
constraints are:

- The structural types that actually occur in the current seed space
- Neutral, single-component, and passing RDKit sanitisation
- The strategy-level descriptor envelope
- Removal of obviously reactive structures
- Deduplication, including against the original seeds

## 5. The three generation strategies

### 5.1 Strategy A: conservative reinforcement

- Target count: `12000`
- Main clusters: `SMILES Transformer 2 / 7 / 9`
- Cross-reference: `GROVER 1 / 4 / 6 / 9`, `ECFP 1 / 3 / 4`
- Design focus:
  - local substitution
  - light changes in fluorination
  - small adjustments to chain length
  - switching branches
  - conservative rewriting on rings

This strategy goes for quality, a high success rate, and proximity to regions
already known to work.

### 5.2 Strategy B: bridging expansion

- Target count: `6000`
- Main clusters: `SMILES Transformer 4 / 6`
- Cross-reference: `GROVER 5 / 8 / 9`, `ECFP 4`
- Design focus:
  - ether/ester/carbonate bridge
  - scaffold grafting
  - joining fragments from two sources

This strategy explores the transition zones between clusters, balancing
plausibility against novelty.

### 5.3 Strategy C: frontier exploration

- Target count: `2000`
- Main clusters: `SMILES Transformer 1 / 3 / 5 / 8`
- Cross-reference: `GROVER 2 / 3 / 7 / 10`
- The noise cluster is not used as a primary source by default
- Design focus:
  - specialist additive
  - exploring highly fluorinated regions
  - fluorinated scaffolds with several heteroatoms
  - structural modification in larger steps

This strategy has the highest novelty and should have the strictest filtering.

## 6. Mapping back into the spaces, and selection

Every candidate that passes the basic filters is mapped back into all three
spaces, recording:

- nearest seed
- nearest cluster
- similarity to the nearest seed
- whether it lands in a target region

The final selector weighs:

- structural validity
- uniqueness after deduplication
- how well it hits the intended region
- novelty
- consistency across the spaces
- gain in cluster coverage
- whether the descriptors stay inside a sensible envelope

The final candidate table carries at least:

- `candidate_id`
- `smiles_canonical`
- `target_strategy`
- `source_seed_ids`
- `target_cluster`
- `rule_pass`
- `novelty_score`
- `coverage_score`
- `selector_score`
- `selection_reason`

## 7. Where LLM4OPT sits

In this project `LLM4OPT` is not a new molecular representation model. It is the
optimisation and decision layer.

In v1:

- the default backend is `heuristic`
- an `llm4opt` interface is reserved

Its eventual responsibilities:

- summarise the coverage gaps of the current round
- allocate the strategy budget for the next round
- rank borderline candidates
- choose which seeds feed back in

In other words, `LLM4OPT` belongs at the candidate-selection and round-scheduling
stage, not as a replacement for the LLM that generates SMILES.

## 8. What is implemented

`Molecular_Space_Generation/` already implements:

- context building
- rulebook generation
- prompt construction
- raw candidate generation
- RDKit post-filtering
- mapping back into the spaces
- selection and report output
- the `heuristic` selection backend
- a placeholder for the `llm4opt` interface

A `template` generation backend is also provided, for local smoke tests.

Note:

- The `template` backend only proves the workflow runs end to end.
- A research-grade library of `20000+` deduplicated candidates requires the `llm`
  backend.
