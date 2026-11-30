# Paper-selected electrochemical data

This package contains data for nine tested additives and the shared base
electrolyte (BE). Each condition is represented by one selected cell.

`identities.csv` links original assay IDs, library candidate IDs, structure-derived
names and exact SMILES. F027 (original ID `R2-027`) has CAS 699-30-9.
Published names and original file identifiers are linked in
[naming_map.csv](../../../data/naming_map.csv).
`endpoints.csv` contains long-form endpoints, including BE,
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
manuscript Methods. The Li‖Cu Aurbach protocol used 0.30 mA cm⁻² (0.573 mA),
with `Q_T` = 3.0 mAh cm⁻² (5.73 mAh) and `Q_C` = 0.60 mAh cm⁻² (1.146 mAh).
Li‖Li polarisation is the median absolute voltage in the per-cell step-4
interval [28.5, 30.0) h at 0.4 mA cm⁻² (0.764 mA). Floating voltage uses a
common reference, with per-trace windows for supplementary current traces.
The exported traces preserve recorded observations without smoothing. The
historical field name `polar05_mV` in `conditions.csv` refers to this
same step-4 endpoint.

`provenance.json` records source identifiers, SHA-256 hashes, byte counts and
export metadata. Author-retained intermediate sources use anonymous identifiers
of the form `author_retained:<sha256>`. `raw_manifest.csv` lists the five raw
originals as `raw_01` through `raw_05`, with file formats, byte counts and
SHA-256 hashes. The raw originals are retained by the authors and available on
reasonable request.

Sheet2 in the supplementary workbook `raw_05` supplies the P016 1 wt%
cycling record (269 capacity and 269 CE observations), P016 1 wt% floating
trace (78,150 paired observations) and F012 1 wt% floating trace (74,697
paired observations). The original IDs are `B016` and `R2-012`, respectively.
Source rows 4–272 correspond to cycles 2–270. The terminal 4.9 V hold uses
the common voltage programme and per-trace current steps.

The three compressed full-trace exports are distributed through
[AI4QC/FLEX-Literature](https://huggingface.co/datasets/AI4QC/FLEX-Literature).
The dataset is private and requires access. `hf_manifest.csv` supplies immutable
revision URLs, byte counts and SHA-256 hashes. `provenance.json` lists these
files under `external_exports`. The remaining tabular exports are in this
repository.
