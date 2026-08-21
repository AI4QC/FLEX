# DFT Label Snapshots

This directory stores local DFT label snapshots used to build
LLM virtual-screening candidate cards. Large CSV files here are local-only and
ignored by Git.

Current full generated-stage source table:

```text
dft_ml_library_stage01_10_final_20260613/
  dft_ml_library_stage01_10_final_20260613/
    dft_ml_library_stage01_10_final_20260613.csv
```

The source computation package is stored outside the repository. Preserve its
checksum/export manifest when transferring this local snapshot; do not encode a
workstation-specific absolute path as portable provenance.

Key counts:

- total generated rows: 23,505;
- complete `opt+SP+ESP` rows: 21,131;
- incomplete or failed rows: 2,374;
- unique `generated_pool_index`, `ml_id`, `pool_id`, and SMILES.

The table has been reconciled position-by-position with analysis rows
`mol_0823` through `mol_24327`: all 23,505 SMILES match. Seed rows remain in
the private 24,327-row pool but are excluded from the model-facing set. Use the
full table for candidate-pool construction; the batch builder then retains only
generated rows with `dft_status=complete_sp_esp` (21,131 rows).
