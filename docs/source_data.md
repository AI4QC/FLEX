# Publication Source Data

Four workbooks in `LLM_Virtual_Screening/data/source_data/` contain 24 worksheets:
Figure 2a-f, Figure 3a-g, Figure 4a-f and Figure 6a-e. Each panel has one
worksheet; panels with several tables place them on the same worksheet.
Schematic worksheets describe the artwork. The flat CSV inputs are in
`panels/`, and `workbook_spec.json` defines their order, field types and formulas.
`manifest.json` records file sizes and SHA-256 hashes.

The table below lists the public CSV inputs. Dimensions count data rows and
columns, including formula columns. Numeric display formatting preserves the
stored source precision.

| Worksheet | CSV inputs relative to the Source Data directory | Dimensions (rows x columns) |
|---|---|---|
| Fig2a | `panels/F2_a_schematic.csv` | 1 x 3 |
| Fig2b | `panels/F2_b_projection.csv` | 822 x 6 |
| Fig2c | `panels/F2_c_projection.csv` | 822 x 6 |
| Fig2d | `panels/F2_d_projection.csv` | 822 x 6 |
| Fig2e | `panels/F2_e_direct_metrics.csv` | 15 x 6 |
| Fig2f | `panels/F2_f_expanded_space.csv` | 24,327 x 6 |
| Fig3a | `panels/F3_a_schematic.csv` | 1 x 3 |
| Fig3b | `panels/F3_b_CE.csv` | 9 x 5 |
| Fig3c | `panels/F3_c_retention.csv` | 12 x 8 |
| Fig3d | `panels/F3_d_ratings.csv` | 24 x 6 |
| Fig3e | `panels/F3_e_review_pool.csv`; `panels/F3_e_density_reference.csv` | 75 x 8; 24,327 x 4 |
| Fig3f | `panels/F3_f_review_pool.csv`; `panels/F3_f_density_reference.csv` | 74 x 8; 24,327 x 4 |
| Fig3g | `panels/F3_g_priority.csv` | 149 x 4 |
| Fig4a | `panels/F4_a_schematic.csv`; `panels/F4_a_identities.csv` | 1 x 3; 10 x 10 |
| Fig4b | `panels/F4_b_CE.csv` | 28 x 4 |
| Fig4c | `panels/F4_c_cycling.csv` | 2,853 x 8 |
| Fig4d | `panels/F4_d_R80.csv` | 28 x 3 |
| Fig4e | `panels/F4_e_endpoints.csv` | 10 x 5 |
| Fig4f | `panels/F4_f_composite.csv`; `panels/F4_f_normalized.csv` | 10 x 4; 10 x 8 |
| Fig6a | `panels/F6_a_schematic.csv` | 1 x 3 |
| Fig6b | `panels/F6_b_outcomes.csv`; `panels/F6_b_display_classes.csv` | 9 x 11; 54 x 6 |
| Fig6c | `panels/F6_c_correlations.csv` | 28 x 12 |
| Fig6d | `panels/F6_d_nominations.csv`; `panels/F6_d_density_reference.csv` | 127 x 10; 21,131 x 4 |
| Fig6e | `panels/F6_e_redox_map.csv` | 9 x 10 |

## Fields and units

UMAP coordinates and representation-quality metrics are dimensionless.
`ce_pct`, `retention_pct` and `retention80_pct` are percentages; delta CE is in
percentage points. The F6 `anode_CE_*wt` fields are delta CE, and
`full_cell_retention_*wt` / `full_cell_retention_aggregate` are R80 percentages.
Current is in uA, polarization in mV, capacity in mAh g^-1, time in h, orbital
energies in eV and relative redox potentials in V.

Overall score: equal-weight mean of the five min–max-normalised direct metrics
(Fig. 2 legend). Figure 2e contains 15 direct metric inputs across three
representations; the largest-cluster-fraction direction is reversed before
averaging. The workbook includes these formulas.

Figure 3d contains 24 averaged ratings across four prompt conditions and six
rating dimensions, with equal evaluator weights. Public evaluator labels are
`Expert1` and `Expert2`.

## Experimental records and distribution

The experimental package contains 196 endpoint records for 28 conditions,
including BE. Its 112 representative-cell records identify 84 electrochemical
trace series and 28 full-cell conditions. The trace series comprise 28 Li-Cu,
28 Li-Li and 28 floating-current cells, with 4,317,765 paired time/value
observations. The identical Aurbach BE trace is stored once.

Git contains the endpoints, identities, cycling observations, selection tables
and English protocol. Three dense archives, `li_cu.csv.gz`, `li_li.csv.gz` and
`floating.csv.gz`, are in the
[HF dataset](https://huggingface.co/datasets/AI4QC/FLEX-Literature).
`LLM_Virtual_Screening/data/experimental/hf_manifest.csv` supplies their
revision-specific URLs, sizes and SHA-256 hashes. Dataset access is required.
[The broader HF inventory](hf_release_manifest.csv) lists the DFT, MD, prompt
and committee evidence. Original electrochemical workbooks, Origin files and
acquisition PDFs are retained by the authors and available on request;
`experimental/raw_manifest.csv` contains their integrity identifiers.

The protocol reports three assembled cells per condition. Released traces are
selected representative cells. Missing values remain empty, unavailable R100
values remain empty and C80 censoring is retained. Polarization uses the
[28.5, 30.0) h interval at 0.5 mA cm^-2. Floating-current traces retain their
per-trace windows. Cycling display omissions are recorded separately from
endpoint calculations. Identity annotations are provided in
`experimental/identities.csv`.

## Rebuild the workbooks

Install Node.js and `@oai/artifact-tool`. Set `ARTIFACT_MODULES_DIR` to the
`node_modules` directory containing that package. From the repository root,
use a local runtime directory:

```powershell
$repository = (Get-Location).Path
$taskRuntime = Join-Path $repository '.local/source_data'
New-Item -ItemType Directory -Force -Path $taskRuntime | Out-Null
if (-not (Test-Path -LiteralPath (Join-Path $taskRuntime 'node_modules'))) {
    New-Item -ItemType Junction -Path (Join-Path $taskRuntime 'node_modules') -Target $env:ARTIFACT_MODULES_DIR | Out-Null
}
node LLM_Virtual_Screening/scripts/build_paper_source_data.mjs $repository $taskRuntime
```

The builder reads `panels/*.csv` and `workbook_spec.json` and writes the four
XLSX files. Generated diagnostics and previews are stored in ignored local
output directories.

## Verify saved files

Install NumPy, pandas and openpyxl. The default command checks the Git exports,
all four workbooks and the external-asset inventory:

```powershell
python LLM_Virtual_Screening/scripts/verify_paper_source_data.py --repository .
```

After downloading the three dense trace archives, give their containing
directory to include byte-count and SHA-256 checks:

```powershell
python LLM_Virtual_Screening/scripts/verify_paper_source_data.py --repository . --trace-directory $traceDirectory
```

An explicitly requested missing or mismatched asset produces a nonzero exit
status. Verification reports are written to ignored local output directories.
The [paper reproduction map](paper_reproduction.md) identifies the underlying
workflow tables and the seven-table numerical analysis command.

## Supplementary figure data

The [paper reproduction map](paper_reproduction.md#supplementary-figures) covers
all 34 SI figures. The four Source Data workbooks above cover the main figures.
Under `LLM_Virtual_Screening/data/validation/paper_source/`, `S32_source.csv`
provides the model-support counts for Fig. S31; `score_heatmap_source.csv`
contains the raw scores supplied in Supplementary Data 4; and `S35_source.csv`
and `S35_membership_source.csv` provide redox coordinates and set memberships
for Fig. S34. `LLM_Virtual_Screening/results/third_round/F6_evidence_pairs.csv`
supplies the tested-additive CE classes and median R80 used in that figure.
`LLM_Virtual_Screening/data/validation/dft_summary_prospective.csv` provides
the candidate DFT values in Fig. S34 and Table S26. File basenames remain the
data identifiers.
