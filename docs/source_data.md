# Publication Source Data

Four workbooks in `LLM_Virtual_Screening/data/source_data/` contain 24 worksheets,
one worksheet for each main-figure panel: Figure 2a-f, Figure 3a-g, Figure 4a-f
and Figure 6a-e. Schematic panels describe their content instead of presenting
invented measurements. Figure 5 and separate SI workbooks are excluded.

The workbook inputs are the flat English-header CSVs in `source_data/panels/`.
`workbook_spec.json` defines source types, panel order, notes and the explicitly
labelled Figure 2e reconstruction formulas. A panel may contain more than one
flat table on its single worksheet. Values retain source precision; numeric
display formatting does not round the stored values.

Source identifiers below use logical roots. `paper_figures/` denotes the
preserved figure workspace, `committee_evidence/C3/` the accepted C3 evidence
bundle, and other repository-relative identifiers the existing repository
sources. These identifiers and SHA-256 hashes identify original inputs; they
are not dependencies of the public workbook rebuild command.

| Panel / worksheet | Actual original source | Exported table dimensions (data rows x columns) |
|---|---|---|
| 2a / Fig2a | `paper_figures/work/F2/Figure2.pptx`, panel inventory | Schematic 1 x 3 |
| 2b / Fig2b | `Molecular_Space_Definition/outputs/space_analysis/current_822/data/ecfp/ecfp_projection.csv` | ECFP coordinates and assignments 822 x 6 |
| 2c / Fig2c | Same analysis, `gnn/gnn_projection.csv` | GROVER coordinates and assignments 822 x 6 |
| 2d / Fig2d | Same analysis, `st/smiles_transformer_projection.csv` | SMILES Transformer coordinates and assignments 822 x 6 |
| 2e / Fig2e | `paper_figures/source/data/tables/representation.csv` | Fifteen direct metric inputs, 15 x 6; includes two formula columns |
| 2f / Fig2f | `Molecular_Space_Generation/outputs/staged_generation_20k_current822/figures/stage_10_fixed_reference_evolution/fixed_reference_stage_points.csv` | Fixed final coordinates and entry stages 24,327 x 6 |
| 3a / Fig3a | `paper_figures/work/F3/Figure3.pptx`, panel inventory | Schematic 1 x 3 |
| 3b / Fig3b | `paper_figures/work/F4/data/conditions.csv` | Three pilot additives at three concentrations, 9 x 5 |
| 3c / Fig3c | `paper_figures/work/F3/panels/source/retention.csv` | BE and three pilot additives at cycles 10, 25, 50; 12 x 8 |
| 3d / Fig3d | `paper_figures/source/data/ratings/summary.csv`, Combined matched subset | Four prompt conditions x six rating dimensions, 24 x 6; evaluator labels Expert1/Expert2 |
| 3e / Fig3e | `paper_figures/source/data/tables/scores.csv` and `space.csv` | Pilot pool 75 x 8; density-reference coordinates 24,327 x 4 |
| 3f / Fig3f | Same score and coordinate sources | Feedback-guided P4 pool 74 x 8; density-reference coordinates 24,327 x 4 |
| 3g / Fig3g | `paper_figures/source/data/tables/scores.csv` | Pool-specific mean testing-priority scores 149 x 4; 24 identities occur in both pools |
| 4a / Fig4a | `paper_figures/work/F4/Figure4.pptx`, panel inventory and `data/identities.json` | Schematic 1 x 3; nine additive identities and BE 10 x 10 |
| 4b / Fig4b | `paper_figures/work/F4/data/conditions.csv` | Twenty-seven additive conditions and one shared BE row, 28 x 4 |
| 4c / Fig4c | `paper_figures/work/F4/data/cycling.csv` | Selected 3 wt% capacity curves and the first 50 cycles of B016 1 wt%, 2,853 x 8 |
| 4d / Fig4d | `paper_figures/work/F4/data/conditions.csv`, `endpoints.csv` | Concentration-specific R80 with one shared BE row, 28 x 3 |
| 4e / Fig4e | `paper_figures/work/F4/data/scores.csv` | Existing concentration-median endpoint summaries for nine additives and BE, 10 x 5 |
| 4f / Fig4f | `paper_figures/work/F4/data/scores.csv`, `normalized.csv` | Composite scores 10 x 4; existing normalized endpoints 10 x 8 |
| 6a / Fig6a | `paper_figures/work/F6/Figure6.pptx`, panel inventory | Schematic 1 x 3 |
| 6b / Fig6b | `committee_evidence/C3/F6_evidence_pairs.csv`; `paper_figures/work/F6/data/c3/display_endpoint_classes.csv` | Nine measured additive/cleavage records 9 x 11; displayed CE/R80 bars and classes 54 x 6 |
| 6c / Fig6c | `committee_evidence/C3/F6_heatmap.csv` | All supplied 28 Spearman correlations and their orientations/judgements, 28 x 12 |
| 6d / Fig6d | `committee_evidence/C3/molecule_checks.csv`; shared `space.csv`; `paper_figures/work/F6/data/c3/density_ids.csv` | P4/P5 untested primary nominations 127 x 10 (67 P4, 60 P5); fixed reference 21,131 x 4 |
| 6e / Fig6e | `committee_evidence/C3/F6_evidence_pairs.csv` | Nine redox coordinates, R80 bubble values, cleavage and window flags, 9 x 10 |

UMAP coordinates and representation-quality metrics are dimensionless.
`ce_pct`, `retention_pct` and `retention80_pct` are percentage values; delta CE
is in percentage points. The F6 `anode_CE_*wt` fields are delta CE, and
`full_cell_retention_*wt` / `full_cell_retention_aggregate` are R80 percentages.
Current is in uA, polarization in mV, capacity in mAh g^-1, time in h, orbital
energies in eV, and relative redox potentials in V. The original endpoint names
are preserved where they identify a frozen scientific field.

The Git-tracked `data/experimental/` package contains 196 endpoint records for
28 conditions, including BE; 112 representative-cell records identify 84
electrochemical trace series and 28 full-cell conditions. The 84 series are
28 Li-Cu, 28 Li-Li and 28 floating-current cells, containing 4,317,765 paired
time/value observations. Their three gzip files, `floating.csv.gz`,
`li_cu.csv.gz` and `li_li.csv.gz`, remain on local disk at `experimental/traces/`
and are ignored by Git. `experimental/hf_manifest.csv` declares their verified
HF paths, sizes, SHA-256 hashes and immutable revision. They are uploaded to
the [private dataset](https://huggingface.co/datasets/AI4QC/FLEX-Literature/tree/e611c7e62aa5ab25ff3724d9e8990e59972586c6/paper_evidence/2026-11-04); authorized access is required. A clean clone does not contain those three files.
Cycling observations, endpoints and cell tables remain in Git. The shared
identical Aurbach BE trace is exported once.
These are selected paper records, not all cells from the original workbooks.
The 39-row English protocol includes current manuscript-reported BE formulation,
cell assembly and assay programs, plus explicit remaining method gaps. Its
source is `manuscript/sections/2_Method.tex`, with the source hash in the table.
The current manuscript supersedes older pending setup fields in the figure
workspace notes. It reports three assembled cells per condition; it does not
make the single released representative trace an average of three cells.

`experimental/README.md` explains identities, endpoint authority, selected-cell
arrays, original acquisition order and display-tail omissions. Missing values
remain empty. R100 is not extrapolated, C80 censoring is retained, polarization
uses the verified [28.5, 30.0) h step, and supplemental floating traces preserve
their per-trace windows. Raw workbooks, Origin files and internal PDFs remain
local. Their anonymous integrity list is maintained in `experimental/raw_manifest.csv`.

Figure 2e requires manuscript/source review:

Figure 2e's original full-precision overall-score table is unavailable. The
   workbook preserves all 15 direct metrics and transparently reconstructs
   min-max normalization across the three representations, reverses the
   largest-cluster-fraction direction and averages the five metrics equally.
   These are caption-defined reconstruction values, not certified exact original
   plotted overall values. Accepted printed trustworthiness precision is retained.
Figure 3d uses the authors' confirmed public evaluator labels `Expert1` and
`Expert2`. Its existing equal weights and all 24 averaged rating values are
unchanged. Original frozen rating sources and their hashes are preserved;
public naming does not alter or replace those records.

The recorded R2-027 CAS conflict is also retained explicitly in the identity
table. Later manual PowerPoint layout edits are not reproduced by the numerical
exports. None of these outputs claims full editable reconstruction of all paper
figures, native Excel application testing, a raw-data repository deposit or a
new scientific analysis.

Reading and analysing the public CSVs, or running the Python verifier, does not
require Codex. XLSX authoring specifically requires Node.js and
`@oai/artifact-tool`; an ordinary repository clone does not include that package.
This delivery was authored and verified with the bundled Node.js 24.22.1 runtime
and the Artifact Tool version recorded in `workbook_qa.json`.

To rebuild the four workbooks from public CSVs, provide the directory containing
an available installation of `@oai/artifact-tool` as `ARTIFACT_MODULES_DIR` (the
`node_modules` directory). From the repository root:

```powershell
$repository = (Get-Location).Path
$nodeExe = (Get-Command node).Source
$dependencyModules = $env:ARTIFACT_MODULES_DIR
$taskRuntime = Join-Path $repository '.local/source_data'
New-Item -ItemType Directory -Force -Path $taskRuntime | Out-Null
New-Item -ItemType Junction -Path (Join-Path $taskRuntime 'node_modules') -Target $dependencyModules
& $nodeExe LLM_Virtual_Screening/scripts/build_paper_source_data.mjs $repository $taskRuntime
```

The workbook builder directly reads `panels/*.csv` and `workbook_spec.json`;
it needs no private `records.json`, API credentials, model calls or external
figure workspace. If the junction already exists, reuse it. In Codex, the
optional `load_workspace_dependencies` tool can locate the bundled Node runtime
and package directory; that is an authoring-environment option, not a repository
dependency installed by cloning this project.

The offline saved-file verifier needs NumPy, pandas and openpyxl. Its default
mode validates the Git exports, all four workbooks and the external-asset
manifest. It does not require or claim to have checked absent HF assets:

```powershell
python LLM_Virtual_Screening/scripts/verify_paper_source_data.py --repository $repository
```

When the three gzip assets are available locally or have been obtained from a
future deposit, give their containing directory explicitly. Each file's byte
count and SHA-256 must match `experimental/hf_manifest.csv`:

```powershell
python LLM_Virtual_Screening/scripts/verify_paper_source_data.py --repository $repository --trace-directory $traceDirectory
```

An explicitly requested missing or mismatched asset produces a nonzero exit
status. To compare the actual arrays and source-row sequences with the original
NPZ records, both options are required:

```powershell
python LLM_Virtual_Screening/scripts/verify_paper_source_data.py --repository $repository --trace-directory $traceDirectory --figures $figureRoot
```

For authorized source-refresh work, `prepare_paper_source_data.py --repository
REPO --canonical CANONICAL_REPO --figures FIGURE_ROOT` reads existing source
tables/arrays and exports the package. It does not extract every raw workbook
cell, rerun embeddings or perform a model/DFT/MD campaign. It requires the
approved HF declaration and keeps the gzip assets in `external_exports` rather
than Git-local `exports`. It checks generated gzip hashes against that declaration
and does not overwrite the separately maintained experimental README, provenance,
raw manifest or HF manifest. Existing workbook hashes are preserved.

`manifest.json` records source-input hashes, Git-local exports and separately
declared external exports;
`workbook_qa.json` records the four workbook hashes and exact table ranges;
`verification.json` separates this invocation's checks, unavailable assets,
checks not requested, and previously verified trace evidence. Saved-file
comparison checked 467,464 source cells,
including 305,627 numeric cells, with zero observed numeric difference from the
CSV inputs. The earlier completed source comparison matched all 84 selected
time/value arrays and source-row sequences exactly to their original NPZ records.
It also reproduced the existing 28 polarization, 28 floating-current and 28 R80
condition endpoints. This historical evidence is not reported as a fresh source
comparison when the current invocation omits `--figures`. Every
worksheet was rendered and visually inspected. Each
workbook's final Artifact Tool formula scan found no formula-error entries.
Artifact diagnostics and preview PNGs remain in ignored `.local/` directories,
outside the publication package.
