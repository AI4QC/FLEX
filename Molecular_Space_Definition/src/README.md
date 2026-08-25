# Molecular Space Definition Library

Importable library code for molecular-space definition. CLI entry points live in
`scripts/`; the module's primary entry point is
`Molecular_Space_Definition/run_space_analysis.py`. See
`docs/repository_conventions.md`.

Subpackages:

- `analysis/`
  - Molecular-space representation, clustering, comparison, quality assessment,
    and result publishing.
- `common/`
  - Shared chemistry utilities (SMILES canonicalization, neutral single-component
    validation, electrolyte-family classification) reused by
    `Molecular_Space_Generation`.
