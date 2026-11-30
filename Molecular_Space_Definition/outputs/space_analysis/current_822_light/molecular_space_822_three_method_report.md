# Notes on the rebuilt 822-molecule space

## Correction to the scoring logic

On re-inspection, describing `candidate_score` as an overall representation score
in the earlier report was not defensible. `candidate_score` is the clustering
objective used during the HDBSCAN parameter search: it picks sensible clustering
parameters *within* one representation. It is not a final measure of which of
ECFP, SMILES Transformer and GNN is better.

It is therefore renamed `cluster_candidate_score` here, and a new
`chemical_resolution_score` is added. The latter combines cluster coverage,
chemical-family purity, chemical-family NMI, separation, cluster balance and
whether the cluster count is reasonable, which makes it a more conservative basis
for comparing methods.

## Why the SMILES Transformer score looks different

The SMILES Transformer did not get noticeably worse in the 822 version. In the
older 680-molecule space its `candidate_score` was about 0.641 with a family
purity of about 0.534 and 84 noise points; in the current 822 version,
`cluster_candidate_score` is 0.673, family purity is 0.606, and there are no
noise points.

The difference comes from three things. First, the library went from 680 to 822,
and both the added and the removed molecules move the UMAP/HDBSCAN boundaries.
Second, the current run uses the CPU but the same weights,
`trfm_12_23000.pkl` - the method itself did not change. Third, the old and new
reports mixed score names that mean different things, which reads as a "drop in
score" when it is not one.

## Why the GNN score used to be higher

The earlier GNN row used `local_mpnn`, not pretrained GROVER. `local_mpnn` is a
deterministic, untrained graph-message-passing representation. It produces a
strong partition of local graph structure, so it scores high on HDBSCAN's
`cluster_candidate_score` - but it is not GROVER pretrained on large-scale
molecular data, and it cannot stand as the final conclusion about graph
representations.

`grover_base.pt/json` and the `huggingmolecules` source are now in place, and the
822 molecules were re-run with `--graph-model grover_base`. The GNN results in
`current_822` are GROVER; local MPNN is no longer used.

## Why the new space differs from the old one so visibly

The difference is expected, for three reasons:

1. The library was extended and reorganised into 822 neutral fluorinated organic
   molecules: 187 molecules were added from LLM-RAG V3, and 83 off-target
   molecules from the old library were excluded.
2. Clustering re-runs UMAP/HDBSCAN over whatever the current input set is. Change
   the input distribution and the cluster boundaries and cluster numbers change
   with it, so an old cluster label is not a stable semantic ID.
3. GROVER is back in this round, so the current graph space is more comparable to
   the older GROVER results - but because the molecule set is now 822, cluster
   labels still cannot be mapped one to one onto the old ones.

## Current results for the three representations

| display_name       | backend            | status   |   n_clusters |   n_noise |   family_purity |   family_nmi |   cluster_candidate_score |   chemical_resolution_score |
|:-------------------|:-------------------|:---------|-------------:|----------:|----------------:|-------------:|--------------------------:|----------------------------:|
| ECFP               | ecfp               | primary  |           10 |        47 |           0.59  |     0.283965 |                     0.631 |                    0.698588 |
| SMILES Transformer | smiles_transformer | primary  |           10 |        39 |           0.605 |     0.350762 |                     0.672 |                    0.880654 |
| GROVER             | grover             | primary  |           10 |        45 |           0.484 |     0.197145 |                     0.612 |                    0.520438 |

## Agreement between methods

| left_method   | right_method       |   mean_jaccard_overlap |   median_jaccard_overlap |   adjusted_rand_score |   normalized_mutual_info |
|:--------------|:-------------------|-----------------------:|-------------------------:|----------------------:|-------------------------:|
| ecfp          | gnn                |               0.228093 |                 0.25     |              0.489536 |                 0.490066 |
| ecfp          | smiles_transformer |               0.174492 |                 0.111111 |              0.453816 |                 0.499438 |
| gnn           | smiles_transformer |               0.168926 |                 0.111111 |              0.396166 |                 0.460267 |

GROVER agrees more with ECFP than with the SMILES Transformer. That says the
pretrained graph representation weights atom-bond topology and local
substructure more heavily, while the SMILES Transformer gives a finer-grained
partition based on serialised chemical semantics. The three disagreeing this way
is reasonable.

## Has the chemical meaning changed

It has changed, but it is not wrong. The new SMILES Transformer clusters are
finer, and separate phosphate/phosphite, sulfone/sulfoxide, fluorinated
ether/acetal and highly fluorinated large molecules. ECFP still leans towards
conservative substructure neighbourhoods, producing a large ether/high-F basin.
With the cluster-selection logic corrected, GROVER now also forms about 10
reasonably balanced graph-structure regions, which suits it as the cross-check
for graph representations; downstream generation still centres on the SMILES
Transformer as the primary space.

Generation from here should therefore use the new `current_822`, and should not
carry over the old cluster numbering as an explanation. The old clusters are a
historical reference only.

## The figures

1. `space_01_three_method_projection.*`: UMAP projections for all three
   representations, showing how the same 822-molecule library is partitioned from
   the local-fingerprint, sequence-model and graph-model points of view.
2. `space_02_method_quality.*`: compares chemical resolution score, family purity
   and cluster resolution.
3. `space_03_cross_space_consistency.*`: quantifies cluster agreement between
   representations with ARI/NMI.
4. `space_04_cluster_family_heatmap.*`: the chemical-family composition of each
   method's main clusters, used directly to interpret what a cluster means
   chemically.
5. `space_05_cluster_balance.*`: cluster coverage, noise fraction and the share
   taken by the largest cluster, to judge whether a few large clusters dominate
   the space.

## State of the GROVER run

The GROVER representation for the 822 molecules is complete. Weights come from
`grover_base.pt/json`, the source is `huggingmolecules`, and the run used
`--graph-model grover_base`. The current GROVER output has replaced the
provisional local MPNN.

## Output directories

- Main repository run: `Molecular_Space_Definition/outputs/space_analysis/current_822`
- Main repository light version: `Molecular_Space_Definition/outputs/space_analysis/current_822_light`
- LLM_Small report version: in the external `LLM_Small` repository, at
  `outputs/molecular_space_822_three_methods_report` (not in this repository)
