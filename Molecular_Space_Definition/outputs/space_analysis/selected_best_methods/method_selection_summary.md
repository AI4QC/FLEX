# Method Selection Summary

This folder keeps only the best method from each representation family.

## ECFP

- Selected method:
  `Morgan radius2 2048bits`
- Why selected:
  strongest structural baseline for conservative local-substructure neighborhoods.
- Current `heuristic_overall_score`:
  about `0.348`

## Smiles_LLM

- Selected method:
  `SMILES Transformer pretrained`
- Why selected:
  strongest fine-grained overall chemistry map after cluster refinement, with clear separation of aromatic fluorinated motifs, cyclic carbonates, sulfone or imide motifs, phosphate-like additives, and several ether subfamilies.
- Current `heuristic_overall_score`:
  about `0.774`

## GNN

- Selected method:
  `GROVER pretrained graph`
- Why selected:
  strongest graph-based partition, with useful separation of aromatic additives, cyclic carbonates, perfluoro esters, multiple ether subfamilies, salt-like sulfone motifs, and bridge chemistry.
- Current `heuristic_overall_score`:
  about `0.633`

Overall reading:

- `ECFP` is the structural control.
- `SMILES Transformer` is the strongest overall fine-grained map.
- `GROVER` is the strongest graph-space corroboration.
- `ChemBERTa(cls)` and `MHG-GED` remain available in their family folders as stable coarse semantic control and coarser graph comparison.

Where the scores are stored:

- `data/quality_assessment/method_quality_summary.csv`

What the scores mean:

- `candidate_score`
  - internal score used to pick the best clustering parameter setting inside one method.
- `heuristic_overall_score`
  - final normalized comparison score across methods.
