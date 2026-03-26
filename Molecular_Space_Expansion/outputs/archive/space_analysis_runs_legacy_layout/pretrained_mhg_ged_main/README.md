# pretrained_mhg_ged_main

This is a main four-space run.

Methods:

- `ecfp`
- `smiles_lm` = ChemBERTa with local GPU inference and CLS pooling
- `smiles_transformer`
- `gnn` = pretrained `MHG-GED`

Use this run when you want the graph backend to be a pretrained molecular graph autoencoder rather than the fallback `local_mpnn`.
