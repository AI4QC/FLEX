# Method Selection And Cluster Notes

All four representations produce cluster outputs under `data/`.

Why the detailed per-cluster chemical writeup is focused on the graph branch:

- The project needed one final operational cluster map for expansion planning.
- The selected operational map is the graph representation, because graph-space clusters were the most chemically interpretable for this dataset.
- The other representations are still valuable and their cluster behavior is summarized below.

## ECFP

- 5 clusters, 24.1% noise, silhouette 0.076.
- Main behavior:
  broad local-topology grouping, especially a large ether-rich basin.
- Interpretation:
  useful structural baseline, but weak geometric separation and not ideal as the sole final map.

## ChemBERTa CLS

- 3 clusters, 26.8% noise, silhouette 0.286.
- Main chemistry captured:
  fluorinated cyclic carbonates separate cleanly, fluorinated aromatics form a compact smaller cluster, and a large mixed solvent basin remains.
- Interpretation:
  a balanced semantic SMILES space, but less resolved than the selected graph map.

## SMILES Transformer

- 8 clusters, 45.4% noise, heuristic overall score 0.595, the highest among the four methods.
- Main chemistry captured:
  high-fluorination ethers, ester/carbonate groups, sulfones, phosphate-like additives, aromatic fluorinated ethers, and several narrow specialist islands.
- Why it was not selected despite the highest score:
  the score is boosted by very pure clustered subsets, but nearly half the dataset is labeled as noise and the space becomes too fragmented for one stable expansion map.
- Interpretation:
  excellent exploratory control representation, but not the best final global cluster map.

## GNN with MHG-GED

- 5 clusters, 33.2% noise, silhouette 0.481, cluster gap 0.399.
- This is the final selected map because it gives chemically interpretable medium-granularity structure:
  cyclic fluorinated carbonates, perfluoroaromatics, bridge motifs, and the broad ether-rich solvent basin separate in a usable way.


Conclusion:

- `SMILES Transformer` is the strongest exploratory sequence-model control.
- `MHG-GED` is the strongest final expansion-planning representation.
- `GROVER` is the strongest coarse-coverage graph comparison.
