# Analysis Library

Importable molecular-space analysis code. The CLI tools that drive it live in
`Molecular_Space_Definition/scripts/`.

Main files:

- `space_analysis.py`
  - Core multi-representation space analysis pipeline.
  - Supports `ecfp`, `ChemBERTa`, `SMILES Transformer`, `MHG-GED`, and `GROVER`.
  - Also exposes `main()`, so it can be run with
    `python Molecular_Space_Definition/run_space_analysis.py`. It stays here
    rather than in `scripts/` because `Molecular_Space_Generation` imports its
    feature functions.
