# Third-Party Sources

This directory stores local snapshots of upstream source code used by some model adapters and compatibility layers.

Examples:

- `mhg_space/`
- `huggingmolecules_src/`
- `grover_src/`
- `smiles_transformer_src/`

These files are runtime dependencies rather than core scientific outputs, so this directory is normally excluded from GitHub.

Reconstruct the supported local copies with:

```bash
python Molecular_Space_Definition/scripts/analysis/download_model_assets.py --assets all
```
