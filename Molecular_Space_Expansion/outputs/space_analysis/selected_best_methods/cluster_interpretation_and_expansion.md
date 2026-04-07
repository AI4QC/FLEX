# Cluster Interpretation And Expansion

This file gives the concise reading of the three selected best methods.

## ECFP

- Main meaning:
  conservative structural neighborhoods.
- Most important clusters:
  aromatic fluorinated motifs; cyclic carbonate or ester motifs; perfluorocyclic rigid motifs; small oxygenated-ring bridges.
- Best use:
  structural baseline and local-edit control.

Detailed file:

- `../ECFP/morgan_radius2_2048bits/cluster_interpretation_and_expansion.md`

## SMILES Transformer

- Main meaning:
  strongest fine-grained chemistry partition.
- Most important clusters:
  aromatic fluorinated ethers; phosphate or phosphite additives; cyclic carbonates; sulfone or imide motifs; compact ester islands; several fluorinated ether subfamilies.
- Best use:
  final detailed chemistry-space interpretation.

Detailed file:

- `../Smiles_LLM/smiles_transformer_pretrained/cluster_interpretation_and_expansion.md`

## GROVER

- Main meaning:
  strongest graph-based partition.
- Most important clusters:
  aromatic additive region; cyclic carbonate region; compact perfluoro ester region; long-chain ether region; short ether region; salt-like sulfone region; phosphorus-rich bridge region.
- Best use:
  graph-space corroboration of the chemically meaningful regions seen in sequence space.

Detailed file:

- `../GNN/pretrained_grover_graph/cluster_interpretation_and_expansion.md`
