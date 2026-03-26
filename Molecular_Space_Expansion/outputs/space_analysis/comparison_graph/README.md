# Comparison Graph

This is the alternate four-representation comparison directory.

Representations included:

- `ecfp`
- `smiles_lm_chemberta_cls`
- `smiles_transformer_pretrained`
- `gnn_grover`

Why this directory exists:

- It keeps the same non-graph branches as `main_result`.
- The graph branch is replaced by pretrained `GROVER`.
- This makes the graph-backend tradeoff easy to inspect directly.

Read first:

- `method_notes.md`
- `cluster_notes.md`
- `figures/gnn_grover_projection.png`
