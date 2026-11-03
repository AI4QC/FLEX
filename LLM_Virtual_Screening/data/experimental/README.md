# Paper-selected electrochemical data

This package contains nine tested additives and the shared base electrolyte (BE).
It preserves the existing selected records; it does not create independent
replicates or recalculate the scientific endpoints.

`identities.csv` links paper labels, candidate IDs and exact SMILES. The recorded
R2-027 CAS conflict remains explicit. Chemical names are display names and do
not imply independent catalogue verification. `endpoints.csv` is the current
long-form endpoint authority, including BE, missing values and censoring.
`conditions.csv` contains concentration-specific summaries. `scores.csv`,
`normalized.csv` and `sensitivity.csv` preserve existing analysis outputs.

`representative_cells.csv` identifies only selected cells. `traces/li_cu.csv.gz`,
`li_li.csv.gz` and `floating.csv.gz` preserve acquisition order, source row
numbers and full selected voltage/current traces. The identical shared Aurbach
BE curve is exported once. `traces/cycling.csv` preserves selected full-cell
capacity and CE observations. `si_cycle_display.csv` records a display-only
tail omission; endpoints are not recalculated from clipped curves.

`protocol.csv` states the available English assay conditions and definitions.
The current manuscript supplies the base electrolyte, assembly and detailed
assay protocol, superseding older pending fields in the figure-workspace notes.
Method-source hashes are recorded; remaining TODOs are explicit. Polarization uses the independently
verified per-cell step-4 interval [28.5, 30.0) h; historical approximate-window
values in cell-selection records are not used. Floating voltage is a common
reference; supplemental current traces use preserved per-trace inferred windows.
No smoothing or replacement of recorded excursions is performed.

`provenance.json` records source identifiers, SHA-256 hashes and the canonical
local raw root under `canonical_raw_storage.roots.round2_originals`. That JSON
string is the complete stable original directory, encoded with reversible
Unicode escapes. Decode it with a JSON reader. Each `raw_manifest.csv` row names
that root and carries its exact original filename as `source_filename_json`;
decode this JSON string before joining it to the root. All five originals were
checked against their recorded SHA-256 and byte lengths on 2026-11-04. Ignored
`raw/` files are optional working copies. The stable original directory is the
canonical source; the originals are not published in Git or Hugging Face.

The supplementary workbook `raw_05` is an adopted source, not an unused final
copy. Its Sheet2 supplied the current B016 1 wt% cycling record (269 capacity
and 269 CE observations), B016 1 wt% floating trace (78,150 paired observations)
and R2-012 1 wt% floating trace (74,697 paired observations). Direct comparison
of those exported observations against the stable workbook found no mismatches
at an absolute numeric tolerance of 1e-10. The existing source audit, adoption
script and five adopted endpoint values are recorded in `provenance.json`.
The workbook has no measured voltage column or explicit cycling index;
voltage-stage and cycle assignments retain their previously confirmed basis.
No scientific endpoints were recalculated during this provenance check.

The three compressed full-trace exports are local, ignored files listed in
`hf_manifest.csv` and `provenance.json` under `external_exports`. Their Hugging
Face deposit is complete in the private AI4QC/FLEX-Literature dataset;
`hf_manifest.csv` supplies immutable revision URLs and verified hashes. Dataset access is required. The remaining tabular exports are tracked in this repository.
