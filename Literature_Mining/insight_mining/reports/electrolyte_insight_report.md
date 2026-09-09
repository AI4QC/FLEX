# Electrolyte Insight Report

## Summary

This report summarises the current state of `electrolyte insight mining` in this
repository.

Sources:

- `results/electrolyte/raw/electrolyte_insight_records_raw.jsonl`
- `results/electrolyte/processed/electrolyte_insight_records_cleaned.jsonl`
- `results/electrolyte/processed/electrolyte_summary.json`

The counting rule in use:

- deduplicate by `doc_id`
- for each `doc_id`, keep the last non-error record
- if a `doc_id` has only error records, keep the last error record

## Cleaned statistics

| Item | Count |
| --- | ---: |
| raw records | 16814 |
| unique doc_ids | 6321 |
| cleaned records | 6321 |
| cleaned successful | 6284 |
| cleaned errors | 37 |
| cleaned electrolyte-relevant | 4228 |

## Main findings

### Electrolyte type

Most frequent types:

- `mixed`
- `solvent`
- `polymer`
- `additive`
- `salt`
- `ionic_liquid`

### Application

Most frequent applications:

- `LIB`
- `Li-S`
- `ASSB`
- `SIB`
- `Li-air`

### Performance targets

Most frequent performance targets:

- `ionic conductivity`
- `oxidation stability`
- `electrochemical stability window`
- `Coulombic efficiency`
- `thermal stability`
- `viscosity`
- `cycling stability`
- `SEI stability`

### Computational descriptors

Most frequent descriptors:

- `binding_energy`
- `HOMO`
- `LUMO`
- `coordination_number`
- `radial_distribution_function`
- `adsorption_energy`
- `activation_energy`
- `diffusion_coefficient`
- `solvation_structure`
- `solvation_energy`

## Interpretation

The results so far support these provisional readings:

- Electrolyte design is a multi-objective balance, not a pursuit of high
  conductivity alone
- Stability, interfacial behaviour, thermal safety and transport properties
  matter at the same time
- Electronic-structure descriptors and solvation/kinetic descriptors are the
  bridging variables that recur most often in the extracted insights

## Limitations

- This is an intermediate result after deduplication, not a manually verified
  final benchmark
- The raw output holds duplicates and error records, so the raw row count must
  not be reported as a result
- Some targets and descriptors still have inconsistent aliases, casing and
  granularity

## Recommended use

Treat this line of results as:

- the base index for organising the knowledge base
- the evidence for continuing to converge the prompts and the schema
- the candidate pool for close reading and spot-checking papers
