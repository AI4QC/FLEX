# Molecular Space Generation Code Review And Modification Recommendations

## Scope Reviewed

The review focused on the generation pipeline and its interface with the space-definition module:

- `Molecular_Space_Generation/scripts/pipeline.py`
- `Molecular_Space_Generation/scripts/config.py`
- `Molecular_Space_Generation/scripts/context_builder.py`
- `Molecular_Space_Generation/scripts/rulebook_builder.py`
- `Molecular_Space_Generation/scripts/prompt_builder.py`
- `Molecular_Space_Generation/scripts/generator.py`
- `Molecular_Space_Generation/scripts/filters.py`
- `Molecular_Space_Generation/scripts/space_mapper.py`
- `Molecular_Space_Generation/scripts/selector.py`
- `Molecular_Space_Generation/tests/test_generation_pipeline.py`
- `Literature_Mining/molecule_extraction/src/llm_siliconflow.py`
- `Molecular_Space_Definition/scripts/analysis/space_analysis.py`

The latest pilot outputs were also checked:

- `Molecular_Space_Generation/outputs/generation/reports/selection_summary.md`
- `Molecular_Space_Generation/outputs/generation/reports/run_manifest.json`
- `Molecular_Space_Generation/outputs/generation/final/candidates_selected_20k.csv`

## Executive Summary

The current pipeline runs successfully end to end, but it is not ready for direct scale-up to `20k`.

The recent `target_unique=30` pilot is operationally successful:

- raw proposals = `134`
- rule pass = `87`
- final selected = `30`
- strategy quotas A/B/C are all satisfied

However, the most important quality signal is currently broken:

- `coverage_score` is `0.0` for all selected molecules

This is not mainly caused by `B`, `I`, or heteroatoms by themselves. It is also not mainly because the LLM "does not understand SMILES rules". The primary problem is that the current implementation of space remapping and coverage scoring is not methodologically sound.

Recommendation:

1. Do not scale directly from the current code to `200` and then `20k`.
2. Fix `space_mapper.py` first.
3. Then redesign `selector.py`.
4. Only after that should prompt and chemistry filters be tightened further.

## Current Pipeline Structure

The current generation flow is:

1. `context_builder.py` loads seed data, cluster summaries, and representative molecules.
2. `rulebook_builder.py` builds strategy rules and representative-cluster guidance.
3. `prompt_builder.py` creates the LLM prompt from strategy and seed batches.
4. `generator.py` calls the LLM and writes raw proposals.
5. `filters.py` performs RDKit validation and simple rule filtering.
6. `space_mapper.py` remaps candidates back into the reference spaces.
7. `selector.py` computes coverage, novelty, consistency, and final ranking.

The overall architecture is reasonable. The main failure is concentrated in steps 6 and 7.

## Priority Findings And Recommendations

### P0. `space_mapper.py` is using an invalid cross-space approximation

#### Current issue

In `Molecular_Space_Generation/scripts/space_mapper.py`, each candidate is first converted to ECFP, then the same ECFP vector is reused for all spaces:

- `ecfp_feat` is used for ECFP nearest neighbor
- `ecfp_feat[: gnn_seed.shape[1]]` is used against GNN seed features
- `ecfp_feat[: smiles_seed.shape[1]]` is used against SMILES Transformer seed features

This is effectively using truncated ECFP as a fake surrogate for GNN and SMILES Transformer embeddings.

As a result, the following fields are not trustworthy:

- `gnn_similarity`
- `smiles_transformer_similarity`
- `gnn_cluster`
- `smiles_transformer_cluster`

This matches the pilot behavior very well:

- `smiles_transformer_similarity` is mostly around `0.00x` to `0.02x`
- `coverage_score` is zero for every selected candidate

#### Why this matters

- The main selection signal is distorted.
- "Near target cluster" is not actually being evaluated in SMILES Transformer space.
- Current chemistry quality cannot be interpreted confidently from the reported mapping outputs.

#### Recommended fix

Replace the current approximation with real candidate re-embedding.

Recommended minimum path:

1. Treat `SMILES Transformer` as the primary mapping space.
2. Compute real candidate embeddings in that space.
3. Map candidates to:
   - nearest seed in SMILES Transformer space
   - nearest target-cluster centroid
   - target-cluster rank among all centroids
4. Delay full GNN remapping if needed; it is secondary to fixing the main space first.

Implementation should reuse existing feature functions from `Molecular_Space_Definition/scripts/analysis/space_analysis.py`:

- `compute_smiles_transformer_features`
- `compute_smiles_lm_features`
- `compute_gnn_features`

Also, do not rely on `seed_dataset.iloc[idx]` unless row order is guaranteed. The mapping between feature row index and `analysis_id` should be explicit.

#### Suggested new outputs

Add explicit real-space columns such as:

- `smiles_transformer_similarity_real`
- `nearest_seed_smiles_transformer_real`
- `smiles_transformer_cluster_real`
- `target_cluster_centroid_similarity`
- `target_cluster_rank_in_smiles_space`

Then phase out the current pseudo-mapping columns.

### P0. `selector.py` defines coverage too rigidly and overuses a bad signal

#### Current issue

In `Molecular_Space_Generation/scripts/selector.py`, coverage is currently:

- `target_cluster == smiles_transformer_cluster`

That means coverage is a hard binary exact-match score. With the current mapper, this collapses to zero almost everywhere. Even after fixing the mapper, this definition is still too brittle because:

- cluster boundaries are not physical boundaries
- near-boundary molecules may land in adjacent clusters while still being useful
- exact cluster equality is too harsh for exploration tasks

There is a second problem in the current score:

- `novelty_score = 1 - smiles_transformer_similarity`
- then `selector_score` adds `1 - smiles_transformer_similarity` again

So the same similarity term is effectively counted twice, and that similarity is currently unreliable anyway.

#### Recommended fix

Split coverage into two layers:

1. `coverage_strict`
   - keep exact cluster match as a strict hit flag
2. `coverage_soft`
   - compute from target-centroid similarity
   - or target-cluster rank among centroids
   - or whether the target cluster is in top-k nearest clusters

Then use a clearer selector structure:

- validity: `rule_pass`
- space proximity: `coverage_soft`
- exact target hit: `coverage_strict`
- cross-space consistency: `consistency_score`
- novelty: `novelty_score`

If only SMILES Transformer remapping is fixed in the first iteration, then `consistency_score` should be temporarily downweighted instead of pretending ECFP-to-GNN and ECFP-to-SMILES signals are valid.

### P1. `prompt_builder.py` is not using the cluster context already available

#### Current issue

`Molecular_Space_Generation/scripts/context_builder.py` already loads:

- `cluster_summaries`
- `representatives`

`Molecular_Space_Generation/scripts/rulebook_builder.py` already stores representative examples under `cluster_rules`.

But `Molecular_Space_Generation/scripts/prompt_builder.py` currently uses only:

- strategy
- target clusters
- allowed edits
- forbidden boundaries
- seed molecules

The target-cluster representative molecules and cluster semantics are not actually injected into the prompt.

#### Why this matters

- The LLM is told which cluster ids to target, but not what those clusters chemically look like.
- The prompt is under-conditioned for "near-space exploration".
- This increases drift and allows chemically odd proposals to mix into the pool.

#### Recommended fix

Enrich prompts with:

1. `2-4` representative molecules for each target cluster
2. short cluster-level chemistry descriptions
3. strategy-specific "features to preserve"
4. boundary examples that should not be crossed
5. a stronger reminder to avoid reagent-like and free-drift structures

Prompt assembly should read more directly from the rulebook rather than duplicating a thinner prompt definition in `prompt_builder.py`.

### P1. `filters.py` is too permissive and not strategy-specific

#### Current issue

`Molecular_Space_Generation/scripts/filters.py` currently applies only basic filtering:

- three `REACTIVE_SMARTS`
- seed element-union restriction
- molecular-weight and heavy-atom envelopes

Main weaknesses:

1. `REACTIVE_SMARTS` is too small.
2. A/B/C strategies mostly share the same seed-wide descriptor envelope.
3. Element policy is only "subset of seed union", which is too coarse.
4. The current filter does not directly address several chemistry issues already observed in practice, such as:
   - some iodine-heavy odd structures
   - some unsuitable sulfonyl fluoride motifs
   - some strange silicon-containing structures

#### Important chemistry note

`B` should not be globally banned.

A better policy is:

- keep `B` allowed in principle
- restrict specific undesirable motifs instead of removing the element entirely
- optionally make the allowance strategy-dependent

#### Recommended fix

Split filters into three layers:

1. base legality
   - keep neutral single-component RDKit validation
2. electrolyte chemistry exclusion layer
   - add stronger motif rules for clearly unsuitable reactive or reagent-like chemistry
3. strategy envelope layer
   - A more conservative
   - B bridge-friendly but not unconstrained
   - C broader but still chemically interpretable

Also add more explicit logging fields such as:

- `disallowed_motif_reason`
- `strategy_envelope_reason`
- `element_policy_reason`

This will make chemistry triage much easier after each pilot.

### P1. `generator.py` does not expose enough runtime progress to the user

#### Current issue

`Molecular_Space_Generation/scripts/generator.py` already saves prompt, response, success checkpoint, and failure logs, which is good.

But terminal feedback is still weak for the most important runtime questions:

- which batch is currently running
- how many records were parsed from the batch
- how many were accepted
- how many cumulative raw candidates now exist

This is why the run can look "stuck" even when it is just waiting on the API.

#### Recommended fix

Add `logger.info` for:

- batch start
- batch success
- parsed count
- accepted count
- cumulative count
- current strategy progress

If real re-embedding is added later, also log:

- mapper backend
- embedding batch size
- candidate progress during remapping

### P2. Tests do not cover the most important failure mode

#### Current issue

`Molecular_Space_Generation/tests/test_generation_pipeline.py` mainly checks:

- the pipeline runs
- outputs are written
- retry and resume behavior works

It does not verify:

- whether mapping is meaningful
- whether coverage is meaningful
- whether prompts include cluster representatives
- whether selector behavior remains misleading when coverage collapses

#### Recommended fix

Add tests for:

1. `space_mapper.py`
   - controlled seed/candidate data with expected nearest-neighbor and cluster behavior
2. `selector.py`
   - separate tests for `coverage_soft` and `coverage_strict`
   - ensure coverage logic is not just a fragile binary collapse
3. `prompt_builder.py`
   - assert representative examples are included in the prompt
4. `filters.py`
   - assert newly added motifs are blocked
   - assert valid `B` chemistry is not accidentally removed
5. integration
   - small template or mocked-LLM flow showing at least nonzero soft coverage after the mapper fix

### P3. `rulebook_builder.py` has a documentation encoding problem

#### Current issue

`Molecular_Space_Generation/scripts/rulebook_builder.py` contains garbled Chinese strings. This may not block generation directly, but it does hurt:

- human review of the rulebook
- maintenance
- downstream reporting and slide preparation

#### Recommended fix

Normalize those strings to a clean UTF-8 source, or switch the human-readable rulebook text to plain ASCII English for robustness.

## Recommended Implementation Order

Do not start by changing everything at once.

Recommended order:

1. fix `space_mapper.py`
2. refactor `selector.py`
3. enrich `prompt_builder.py`
4. tighten `filters.py`
5. extend tests

Reason:

- If mapper and selector remain wrong, later prompt and filter improvements still sit on top of a broken coverage signal.

## Suggested Re-Run Path

Do not jump directly to `200` or `20k`.

Recommended sequence:

1. fix mapper and selector
2. rerun `target_unique=30`
3. if stable, rerun `target_unique=60`
4. if still stable, rerun `target_unique=200`
5. only after the `200` pilot looks chemically and spatially reasonable, consider `20k`

Use a fresh output directory or clean old outputs before each diagnostic rerun.

## Acceptance Criteria For The Next Pilot

Before scale-up, the next pilot should meet at least these conditions:

1. `coverage_soft` is not all zero.
2. `coverage_strict` has at least some nonzero hits.
3. `smiles_transformer_similarity` is not concentrated near zero.
4. obviously reagent-like chemistry is reduced in the final set.
5. A/B/C outputs remain present for the right reasons, not only because quotas forced them in.
6. selection reasons are interpretable and tied to real-space evidence.

## Final Assessment Of The Current Pilot

The current pilot is not useless:

- the workflow runs
- the LLM batches completed
- raw generation and rule filtering both produced material

But it is also not sufficient evidence for immediate large-scale expansion:

- `coverage_score = 0` for all selected candidates means the main space-alignment objective is not being measured correctly
- selector decisions are currently built on distorted mapping outputs
- therefore the current run does not yet support a confident conclusion that the generated set truly stays near the intended chemical space

The correct next step is to fix the code first, then rerun pilots, then scale.
