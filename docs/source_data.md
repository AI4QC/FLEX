# Publication Source Data

This repository provides source data for the figures produced by the FLEX workflow (Figs. 2, 3, 4 and 6, and Supplementary Fig. 9). Source data for the interfacial characterisation and pouch-cell tests (Fig. 5) are provided with the paper.

The four workbooks in `LLM_Virtual_Screening/data/source_data/` contain 19
worksheets, one per panel in Figs. 2, 3, 4 and 6. Where a panel uses several
tables, the worksheet groups them under separate headings. Schematic
worksheets describe the artwork. The flat CSV inputs are in
`LLM_Virtual_Screening/data/source_data/panels/`. The workbook specification
defines worksheet order, field types and formulas. The manifest records
export sizes and SHA-256 hashes. Published names and original file identifiers
are linked in the naming map.
[Workbook specification](../LLM_Virtual_Screening/data/source_data/workbook_spec.json) ·
[Manifest](../LLM_Virtual_Screening/data/source_data/manifest.json) ·
[Naming map](../data/naming_map.csv)

| Workbook | Worksheet | Contents | CSV files in `panels/` (rows × columns) |
|---|---|---|---|
| [Figure 2](../LLM_Virtual_Screening/data/source_data/SourceData_Figure2.xlsx) | Fig2a | Literature curation, representation selection and expansion workflow | `F2_a_schematic.csv` (1 × 5) |
| | Fig2b | UMAP coordinates and cluster labels for the 822 molecules in all three representations, with representation metrics and scores | `F2_b_ecfp_projection.csv` (822 × 7)<br>`F2_b_grover_projection.csv` (822 × 7)<br>`F2_b_smiles_transformer_projection.csv` (822 × 7)<br>`F2_b_direct_metrics.csv` (15 × 6)<br>`F2_b_representation_scores.csv` (3 × 3) |
| | Fig2c | Final-space projection of 24,327 molecules with expansion stages, and stage-0 inset coordinates | `F2_c_expanded_space.csv` (24,327 × 7)<br>`F2_c_stage0_inset.csv` (822 × 7) |
| [Figure 3](../LLM_Virtual_Screening/data/source_data/SourceData_Figure3.xlsx) | Fig3a | Pilot and feedback-guided screening workflow | `F3_a_screening.csv` (2 × 11)<br>`F3_a_pilot_feedback.csv` (3 × 3) |
| | Fig3b | Pilot additive Li‖Cu CE at 1, 3 and 5 wt%, with the BE reference | `F3_b_CE.csv` (9 × 6) |
| | Fig3c | Capacity retention at cycles 10, 25 and 50 for BE and the 3 wt% pilot formulations | `F3_c_retention.csv` (12 × 9) |
| | Fig3d | Expert testing priority for the 75 pilot and 74 feedback nominations | `F3_d_priority.csv` (149 × 6)<br>`F3_d_group_means.csv` (2 × 4) |
| | Fig3e | Pilot review pool, practical-score shortlist and reference-density inputs | `F3_e_review_pool.csv` (75 × 9)<br>`F3_e_density_reference.csv` (24,327 × 4) |
| | Fig3f | Feedback review pool, practical-score shortlist and reference-density inputs | `F3_f_review_pool.csv` (74 × 9)<br>`F3_f_density_reference.csv` (24,327 × 4) |
| [Figure 4](../LLM_Virtual_Screening/data/source_data/SourceData_Figure4.xlsx) | Fig4a | Four-assay schematic and nine additive identities | `F4_a_identities.csv` (9 × 8)<br>`F4_a_schematic.csv` (4 × 3) |
| | Fig4b | Li‖Cu CE change relative to BE | `F4_b_CE.csv` (28 × 8) |
| | Fig4c | Li‖NCM811 cycling for BE and 3 wt% additive through cycle 150 | `F4_c_cycling.csv` (1,522 × 9) |
| | Fig4d | Cycle-80 retention at 1, 3 and 5 wt%, with the BE reference | `F4_d_R80.csv` (28 × 7) |
| | Fig4e | 108 concentration-specific normalised observations, endpoint scaling anchors, nine additive scores and two group medians | `F4_e_observations.csv` (108 × 10)<br>`F4_e_anchors.csv` (4 × 7)<br>`F4_e_scores.csv` (9 × 8)<br>`F4_e_group_medians.csv` (2 × 3) |
| [Figure 6](../LLM_Virtual_Screening/data/source_data/SourceData_Figure6.xlsx) | Fig6a | Blind prediction, evidence review and mechanism-guided rescreening workflow | `F6_a_schematic.csv` (1 × 6) |
| | Fig6b | Free and Li⁺-coordinated reduction potentials, cleavage labels and nominal 3 wt% MD shell occupancy | `F6_b_DFT_reduction.csv` (9 × 11)<br>`F6_b_EC_reference.csv` (1 × 3)<br>`F6_b_MD_shell_counts.csv` (9 × 8) |
| | Fig6c | Spearman correlations between blind rankings or computed descriptors and measured endpoints | `F6_c_correlations.csv` (28 × 11)<br>`F6_c_paired_inputs.csv` (9 × 18) |
| | Fig6d | Untested nominations under the Feedback and Mechanism-guided prompts, with motifs and reference coordinates | `F6_d_nominations.csv` (127 × 12)<br>`F6_d_motif_counts.csv` (2 × 7)<br>`F6_d_density_reference.csv` (21,131 × 4) |
| | Fig6e | Tested-additive EC-relative redox map, CE improvement counts, median R80 and spin-density source information | `F6_e_redox_map.csv` (9 × 17)<br>`F6_e_spin_density.csv` (2 × 23) |

## Fields and units

UMAP coordinates and representation-quality metrics are dimensionless. CE
and capacity retention are percentages, and ΔCE is in percentage points.
Polarisation is in mV and floating current is in µA. Capacity, time, orbital
energies and redox potentials are in mAh g⁻¹, h, eV and V where so labelled.
The Fig. 6b reduction potentials are versus Li/Li⁺. The Fig. 6e redox
coordinates are relative to EC.

For Fig. 2b, the overall score is the equal-weight mean of five min–max-normalised
metrics. Largest-cluster fraction is reversed before averaging. Each of the
three representations contributes one value per metric. Fig. S2 shows values
on their original scales.
For the two-dimensional UMAP projections used for trustworthiness (Supplementary Table S1),
values at k = 15 are averaged over three seeds. Table S1 also gives the
ten-dimensional UMAP and HDBSCAN clustering settings.
The ECFP and GROVER panels use the archived current_822 coordinates. The
SMILES Transformer coordinates also supply the stage-0 inset in Fig. 2c.

For Fig. 4e, each endpoint is scaled using the range across the nine additive
concentration medians and BE. Floating current and polarisation are
benefit-oriented by reversing their directions. The plotted points use
concentration-specific data and can lie outside [0, 1]. Each additive score
averages the four normalised endpoints at their concentration medians.

Fig. S9 shows the expert explanation ratings. Table S6 gives exact means and
individual ratings. The 24 plotted means are also available as a
[CSV](../LLM_Virtual_Screening/data/source_data/supplementary/S09_explanation_ratings.csv).

Fig. 6e includes file identifiers and crop metadata for the two spin-density
examples. The numerical volume files are retained by the authors.

## Experimental records and distribution

The experimental package contains 196 endpoint records for 28 conditions,
including BE. Its 112 representative-cell records identify 84 electrochemical
trace series and 28 full-cell conditions. The trace series comprise 28 Li–Cu,
28 Li–Li and 28 floating-current cells with 4,317,765 paired time/value
observations. The shared Aurbach BE trace appears once.

Git contains the endpoints, identities, cycling observations, selection tables
and English protocol. Three dense archives, `li_cu.csv.gz`, `li_li.csv.gz` and
`floating.csv.gz`, are in the
[HF dataset](https://huggingface.co/datasets/AI4QC/FLEX-Literature).
`LLM_Virtual_Screening/data/experimental/hf_manifest.csv` supplies their
revision-specific URLs, sizes and SHA-256 hashes. Dataset access is required.
[The broader HF inventory](hf_release_manifest.csv) lists the DFT, MD, prompt
and committee evidence. Original electrochemical workbooks, Origin files and
acquisition PDFs are retained by the authors and available on reasonable
request. Their integrity identifiers are in the
[raw-file inventory](../LLM_Virtual_Screening/data/experimental/raw_manifest.csv).

The protocol reports three independent cells tested per condition and the
released traces represent the selected cells. The Li‖Cu Aurbach protocol used
0.30 mA cm⁻² (0.573 mA), with `Q_T` = 3.0 mAh cm⁻² (5.73 mAh) and
`Q_C` = 0.60 mAh cm⁻² (1.146 mAh). Li‖Li polarisation uses the [28.5, 30.0) h
interval of the 0.4 mA cm⁻² (0.764 mA) step. Floating-current traces retain
their per-trace windows. Cycling display omissions are recorded separately
from endpoint calculations. Unavailable values, including R100 where the
record does not reach cycle 100, remain empty. C80 censoring is retained.
See [protocol.csv](../LLM_Virtual_Screening/data/experimental/protocol.csv) and
[experimental records](../LLM_Virtual_Screening/data/experimental/README.md).

## Manuscript attachments

| Attachment | Contents |
|---|---|
| `SourceData_Figure5.zip` | Figure 5 SEM source metadata, XPS spectra and compositions, XRD spectra and peak positions, and pouch-cell cycling and differential capacity. SEM images are available from the corresponding authors on reasonable request. |
| Supplementary Data 1 · `Data1.zip` | Electrochemical endpoints, scores, normalisation, sensitivity, polarisation and protocol |
| Supplementary Data 2 · `Data2.zip` | DFT settings, numerical results and optimised structures |
| Supplementary Data 3 · `Data3.zip` | MD system and simulation settings, shell/contact statistics, RDFs, enrichment and time blocks |
| Supplementary Data 4 · `Data4.zip` | Mechanism evidence, predictions and decisions, prompts, model scores, rankings, composition and candidate structures |

The [reproduction map](paper_reproduction.md#supplementary-figures) covers
Figs. S1–S36 and Tables S1–S31. Under
`LLM_Virtual_Screening/data/validation/paper_source/`, the archived
`S32_source.csv` supplies model-support counts for Fig. S34g.
`S35_source.csv` and `S35_membership_source.csv` supply coordinates and
set membership for Fig. S36c. The corresponding DFT results are in
`LLM_Virtual_Screening/data/validation/dft_summary_prospective.csv`
and Table S29. `score_heatmap_source.csv` contains model scores supplied
in Supplementary Data 4.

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

Authors can regenerate the CSV inputs and workbook specification using Python
3.11 or later and pandas. This requires the retained figure workspace and the
research repository with the calculation records.

```powershell
python LLM_Virtual_Screening/scripts/prepare_paper_source_data.py --repository . --figures $figureWorkspace --canonical $researchRepository
```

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
The [numerical analysis command](paper_reproduction.md#rebuild-numerical-analysis)
rebuilds the seven analysis tables used by the mechanism figures.
