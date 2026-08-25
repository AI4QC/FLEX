# Candidate and Fixed-Batch Reconstruction

## Restored identity

- Full pool: 24,327 rows = 822 seed/literature + 23,505 generated.
- Candidate IDs preserve analysis order: `mol_0001 -> VS_C00001`; the first
  generated row is `mol_0823 -> VS_C00823 -> pool_00823 -> gen_00001`.
- Generated DFT SMILES match analysis rows 823-24,327 at all 23,505 positions.
- The rebuilt v004 candidate CSV and JSONL match the historical SHA256 values
  exactly.

## Model-facing rule

Seed/literature molecules remain in the private pool for identity and audit,
but are not shown to the models. Formal cards require both:

```text
origin = stage_generated
dft_status = complete_sp_esp
```

This yields 21,131 unique candidates and exposes no private origin, role,
analysis ID, sampling reason, DFT provenance, or MD fields.

## Fixed split

The unsplit cards are sorted by stable analysis/candidate identity. Their row
indices are shuffled once with Python `random.Random(20260615)`, then split into
100-card parts. The result is 212 parts: 211 parts of 100 and one part of 31.
All P0-P4 variants and all models must reuse these exact part files; there is no
per-arm or per-model reshuffle.

Restored outputs are under:

```text
data/candidate_pool/rebuilt_20260822/
data/prompt_batches/rebuilt_20260822/
```

Hashes and invariants are recorded in
`data/prompt_batches/rebuilt_20260822/reconstruction_manifest_20260822.json`.
