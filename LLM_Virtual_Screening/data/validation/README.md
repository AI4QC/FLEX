# Accepted computational validation tables

`dft_summary_prospective.csv` preserves the accepted 2026-11-03 A/B/C assembly:
14 set memberships, 13 unique molecules. VS_C01909 belongs to A and B. These are
computed priorities, not measured electrolyte performance. Source citation JSON
keeps original hashes/pointers; only private absolute source locators are normalized.
`dft_summary_tested.csv` joins nine tested additives from the accepted F6 evidence,
neutral orbital and counterpoise association tables. Field names distinguish free
neutral orbitals, EC-relative redox values and gas electronic association. Native
source status strings are preserved, including review_pending where present.

`dft/` and `md/` preserve accepted manuscript calculation handoff tables. They are
numerical source inputs, not new scientific calculations. Earlier core integrated
JSON/CSV files marked draft/review_pending were not promoted as accepted outputs.
Their SHA256 and exclusion decisions are retained in `../../../docs/curation_sources.csv`.
`md_summary.csv` joins all 28 published systems, including BE and the nine additive
systems at target 1/3/5 wt%. Actual loading and analysis windows remain explicit.
BE enrichment is not applicable and remains blank. MD caveats remain in each row.

`paper_source/` contains accepted S32, S35, ABC membership and score heatmap inputs.
The following offline command reconstructs those four tables and validates them
against the frozen values; it also assembles tested DFT, MD and model-support summaries:

```console
python LLM_Virtual_Screening/scripts/rebuild_public_analysis.py --out analysis-output
```

The seven outputs are rebuilt only from public CSVs. Scientific numeric cells,
booleans, missing fields and candidate/member memberships are checked. No raw
Gaussian/GROMACS logs, cluster scripts or native review wrappers are required.
This is numerical table/plot-input reproduction. Final PowerPoint layouts include
manual assembly; a one-command whole-figure rebuild is not claimed. Original
full-precision accepted ABC calculations are inputs here, not recomputed by this
script. Original source bytes and public hashes are bound in curation_manifest.json.
Package hashes are in manifest.json. A public-safe retrospective methods subset
is in ../../configs/validation_protocol.json; the actual method-route and MD
system tables take precedence over historical prospective execution settings.

Source locator conventions: canonical/ means the read-only scientific repository;
figure_workspace/ means the maintained figure workspace; computation_archive/
means the run-relative part of a historical compute archive. They identify
provenance and do not imply these non-public raw dependencies are included.
No D5, superseded pipeline, F5 synthetic data or operational configuration is added.
