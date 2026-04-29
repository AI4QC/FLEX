# Model Assets

This directory stores local model checkpoints, tokenizers, and caches used by the molecular-space analysis workflows.

These files are runtime assets rather than the primary scientific output of the repository, so this directory is normally excluded from GitHub.

Typical layout:

- `chemberta/DeepChem_ChemBERTa-77M-MTR/`
  - local snapshot of `DeepChem/ChemBERTa-77M-MTR`
- `smiles_transformer/`
  - `trfm_12_23000.pkl`
  - `vocab.pkl`
  - optional helper files such as `vocab_content.txt`
- `mhg_ged/`
  - `pytorch_model.bin`
- `grover/huggingmolecules_cache/`
  - `grover_base.json`
  - `grover_base.pt`

Reconstruct the supported assets locally with:

```powershell
python Molecular_Space_Definition/scripts/analysis/download_model_assets.py --assets all
```

The downloader uses `https://hf-mirror.com` by default because direct access to `huggingface.co` may be unreliable in the current environment.
