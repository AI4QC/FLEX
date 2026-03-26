# legacy_precomputed_local_mpnn

This is the earlier baseline run.

Characteristics:

- `smiles_lm` used a precomputed embedding file instead of local GPU inference.
- `gnn` used `local_mpnn`, which is a deterministic local message-passing fallback rather than a pretrained graph model.
- Keep this run only for historical comparison, not as the current recommended result.
