# Selected Best Methods 822

This folder contains the active 822-molecule molecular-space rebuild.

Methods:
- ECFP: conservative structural fingerprint baseline.
- SMILES Transformer: main sequence-model chemical space for downstream generation.
- GROVER: pretrained graph-space corroboration.

## Method summary

| display_name       | backend            | status   |   n_clusters |   n_noise |   family_purity |   family_nmi |   cluster_candidate_score |   chemical_resolution_score |
|:-------------------|:-------------------|:---------|-------------:|----------:|----------------:|-------------:|--------------------------:|----------------------------:|
| ECFP               | ecfp               | primary  |           10 |        47 |           0.59  |     0.283965 |                     0.631 |                    0.698588 |
| SMILES Transformer | smiles_transformer | primary  |           10 |        39 |           0.605 |     0.350762 |                     0.672 |                    0.880654 |
| GROVER             | grover             | primary  |           10 |        45 |           0.484 |     0.197145 |                     0.612 |                    0.520438 |

`cluster_candidate_score` is the HDBSCAN parameter-search objective. It is not the final representation score.
`chemical_resolution_score` is the conservative comparison score for the current three primary representations.
