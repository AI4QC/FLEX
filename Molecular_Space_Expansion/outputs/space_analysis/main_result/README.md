# Main Result

This is the final selected four-representation result directory.

Representations included:

- `ecfp`
- `smiles_lm_chemberta_cls`
- `smiles_transformer_pretrained`
- `gnn_mhg_ged`

Why this directory is the final main result:

- The graph branch uses pretrained `MHG-GED`.
- This graph space gives the most useful medium-granularity cluster structure for chemical interpretation and downstream expansion planning.
- The directory is called `main_result` because all four representations are included here. The graph backend is specified by the graph subfolder name, not by the directory title.

Read first:

- `method_notes.md`
- `cluster_notes.md`
- `figures/gnn_mhg_ged_projection.png`

## Best Views By Representation Family

### ECFP Best View

![ECFP projection](figures/ecfp_projection.png)

- Morgan fingerprint structural baseline.
- Best read as a conservative local-substructure map with a large ether-rich basin and smaller carbonate / aromatic / sulfone neighborhoods.

### Smiles_LLM Best View

![SMILES Transformer projection](figures/smiles_transformer_pretrained_projection.png)

- Best current sequence-model view.
- Strong narrow chemistry islands, but too fragmented for the final global expansion map.

### GNN Best View

![MHG-GED projection](figures/gnn_mhg_ged_projection.png)

- Final selected graph-space map.
- Best practical medium-granularity cluster structure for downstream expansion planning.
