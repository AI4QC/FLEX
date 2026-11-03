# Paper-selected electrochemical data

This package contains data for nine tested additives and the shared base
electrolyte (BE). Each condition is represented by one selected cell.

`identities.csv` links paper labels, candidate IDs, structure-derived display
names and exact SMILES. The recorded R2-027 CAS conflict is identified in
`cas_status`. `endpoints.csv` contains long-form endpoints, including BE,
missing values and censoring. `conditions.csv` contains concentration-specific
summaries. `scores.csv`, `normalized.csv` and `sensitivity.csv` contain the
endpoint scoring, normalization and sensitivity analysis.

`representative_cells.csv` identifies the selected cells. `traces/li_cu.csv.gz`,
`li_li.csv.gz` and `floating.csv.gz` contain acquisition order, source row
numbers and selected voltage/current traces. The shared Aurbach BE curve is
exported once. `traces/cycling.csv` contains full-cell capacity and CE
observations. `si_cycle_display.csv` defines the display-only tail omission;
endpoints use the full selected records.

`protocol.csv` gives assay conditions, units and endpoint definitions from the
manuscript Methods. Polarization is the median absolute voltage in the per-cell
step-4 interval [28.5, 30.0) h. Floating voltage uses a common reference;
supplementary current traces use per-trace inferred windows. The exported
traces preserve recorded observations without smoothing.

`provenance.json` records source identifiers, SHA-256 hashes, byte counts and
export metadata. Author-retained intermediate sources use anonymous identifiers
of the form `author_retained:<sha256>`. `raw_manifest.csv` lists the five raw
originals as `raw_01` through `raw_05`, with file formats, byte counts and
SHA-256 hashes. The raw originals are retained by the authors and available on
reasonable request.

The supplementary workbook `raw_05`, Sheet2, supplies the B016 1 wt% cycling
record (269 capacity and 269 CE observations), B016 1 wt% floating trace
(78,150 paired observations) and R2-012 1 wt% floating trace (74,697 paired
observations). The workbook has no explicit cycle column; source rows 4-272
correspond to cycles 2-270. It records current without a measured voltage
column. The terminal 4.9 V hold uses the common voltage program and per-trace
current steps. The R2-012 supplementary floating source columns are unlabelled
for concentration; their 1 wt% assignment follows the recorded experimental
condition.

The three compressed full-trace exports are distributed through
[AI4QC/FLEX-Literature](https://huggingface.co/datasets/AI4QC/FLEX-Literature).
The dataset is private and requires access. `hf_manifest.csv` supplies immutable
revision URLs, byte counts and SHA-256 hashes. `provenance.json` lists these
files under `external_exports`. The remaining tabular exports are in this
repository.
