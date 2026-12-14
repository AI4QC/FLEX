# Paper reproduction map

This guide links the current manuscript (Figs. 1–6, Figs. S1–S39 and Tables S1–S35) to
numerical inputs and processing code. Paths use `V` for `LLM_Virtual_Screening`,
relative to the repository root. Short filenames in each row refer to the same
package as its full paths. Published names and original file identifiers are
linked in [naming_map.csv](../data/naming_map.csv).

## Data locations

| Location | Contents |
|---|---|
| Git | Source Data workbooks and panel CSVs for Figs. 2, 3, 4 and 6, the Supplementary Fig. 9 CSV, experimental endpoints and cycling, DFT and MD summaries, screening and committee tables, prompts and scripts |
| [Paper data archives](../data/paper/) | [Data1](../data/paper/Data1.zip) (electrochemistry), [Data2](../data/paper/Data2.zip) (DFT), [Data3](../data/paper/Data3.zip) (MD), [Data4](../data/paper/Data4.zip) (screening and model evidence), and [Fig. 5 source data](../data/paper/SourceData_Figure5.zip) |
| [Hugging Face dataset](https://huggingface.co/datasets/AI4QC/FLEX-Literature) | Frozen prompt batches, accepted model replies and committee records, selected DFT structures/logs, MD inputs/analyses, and dense selected electrochemical traces |
| Authors | The corresponding authors can provide underlying electrochemical and characterisation data, optimised structures, simulation outputs and detailed model responses on reasonable request. |

[The HF inventory](hf_release_manifest.csv) identifies remote objects and archive
members. `V/data/experimental/hf_manifest.csv` supplies the trace download URLs,
revisions, sizes and SHA-256 hashes. The dataset is private and requires access.

The five repository downloads group files by analysis. The accompanying Supplementary Data use a separate `Index.csv` with 93 entries for 6 main figures, 39 supplementary figures, 35 tables and 13 notes. Paths such as `02_Microscopy/`, `06_DFT/grids/` and `08_Randomness_tests/` refer to files in the manuscript package. For access to those records, contact the corresponding authors. The repository retains longer traces and intermediate results where the figures show a subset.

## Paper terms and repository names

| Paper term | Repository files and definition |
|---|---|
| Pilot prompt and Pilot review | `V/results/first_round/` and `V/prompts/li_metal_additive_v006.jsonl`. Five model top-20 lists form a deduplicated pool of 75 candidates. |
| Matched no-feedback prompt | `V/prompts/li_metal_additive_v007_p0.jsonl`, the no-feedback control paired with the feedback-guided conditions. |
| Feedback prompt and ablations | `V/results/second_round/`. The archived prompts `V/prompts/li_metal_additive_v007_p1.jsonl` through `li_metal_additive_v007_p4.jsonl` correspond in order to FP-Positive case only, FP-Cases only, FP-No hypotheses and Feedback prompt. |
| Feedback review | `V/results/second_round/expert_review/` contains the 74-candidate union. `V/results/comparisons/expert_review/` compares it with the pilot pool. Human reviewers use `reviewer1` through `reviewer5`. |
| Committee blind assessment | `V/results/committee/blind/` contains categorical and ordinal predictions, measured comparisons and descriptor baselines. Committee member IDs and human reviewer IDs refer to different roles. |
| Committee evidence review | `V/results/committee/evidence/` contains rules, feedback records and their disposition. Prompts are in `V/prompts/committee/`. |
| Mechanism-guided prompt | `V/results/third_round/` and `V/prompts/li_metal_additive_v009_p6.json`. |
| Feedback and Mechanism-guided nomination comparison | `V/results/third_round/rankings/`, `composition/composition.csv`, `molecule_checks.csv` and `tested_scores.csv`. Composition excludes tested identities after selection, without replacement. Missing scores remain empty. |
| Prospective DFT sets A/B/C | `V/data/validation/dft_summary_prospective.csv`. A is untested Mechanism-guided prompt consensus, B is untested Feedback prompt consensus and C is orbital-signature anhydrides. Fourteen set entries represent thirteen unique molecules. VS_C01909 belongs to A and B. |
| Experimental additives | `V/data/experimental/identities.csv`, `endpoints.csv` and `representative_cells.csv` link BE, P031, P034, P016, F027, F012, F026, F062, F064 and F034 to concentrations, structures and selected cells. |

Campaign manifests and `V/results/third_round/model_settings.json` give the model
IDs, sampling parameters and response-selection rules for their respective
campaigns.

## Main figures

The four repository workbooks cover 19 panels across Figs. 2, 3, 4 and 6.
The panel contents and build commands are listed in the [workbook index](source_data.md).

| Figure | Numerical inputs and processing |
|---|---|
| 1 · FLEX workflow | The workflow is schematic. The output panel draws on the measured 1.5 Ah pouch-cell curves in Fig. 5e and the redox map in Fig. 6e. See `panel_e_pouch_cycles.csv` in the Fig. 5 archive and `F6_e_redox_map.csv` in the Fig. 6 panel data. |
| 2a–c · Molecular-space definition and expansion | Panel b includes the plotted UMAP coordinates, cluster labels and representation scores for ECFP, GROVER and SMILES Transformer. Panel c uses the final-space coordinates, with the stage-0 inset drawn from the SMILES Transformer projection in b. See `Molecular_Space_Definition/outputs/space_analysis/current_822/data/` and `Molecular_Space_Generation/src/plot_fixed_reference_stage_evolution.py`. [Figure 2 workbook](../LLM_Virtual_Screening/data/source_data/SourceData_Figure2.xlsx) |
| 3a–f · Pilot and feedback-guided screening | Panel d shows expert testing priority. Panels e and f map the two review pools. Underlying records are in `V/results/first_round/`, `V/results/second_round/`, `V/results/comparisons/expert_review/` and `V/data/experimental/`. [Figure 3 workbook](../LLM_Virtual_Screening/data/source_data/SourceData_Figure3.xlsx) |
| 4a–e · Four-endpoint experiments | Panel c shows BE and the 3 wt% formulations for up to 150 cycles. Panel e summarises 108 concentration-specific observations, nine additive scores and two group medians. See `V/data/experimental/` for endpoints, cell selection and cycling. [Figure 4 workbook](../LLM_Virtual_Screening/data/source_data/SourceData_Figure4.xlsx) |
| 5a–g · Lead-electrolyte characterisation | [SourceData_Figure5.zip](../data/paper/SourceData_Figure5.zip) contains SEM source metadata, XPS spectra and atomic concentrations, XRD profiles and peak positions, 1.5 Ah cycling and differential capacity (e,f), and 14 Ah charge and discharge curves (g). The archive README links each curve to the cycling records in Fig. S24. |
| 6a–e · Mechanism evidence and design | Panels b–e cover reduction and solvation, evidence–endpoint correlations, untested nominations and the tested-additive redox map with spin-density source identifiers. The spin-density grids are in Supplementary Data, `06_DFT/grids/`. See `V/results/committee/`, `V/results/third_round/`, `V/data/validation/` and the numerical analysis command below. [Figure 6 workbook](../LLM_Virtual_Screening/data/source_data/SourceData_Figure6.xlsx) |

The Fig. 2b overall score is the equal-weight mean of five min–max-normalised
metrics. Largest-cluster fraction uses the reversed direction.

## Supplementary figures

Numbering follows the current Supplementary Information (SI). Archived filenames retain their original numbers. The [Fig. 5 archive](../data/paper/SourceData_Figure5.zip) also contains the supplementary spectra and 14 Ah cycling data.

| Figure | Inputs and processing |
|---|---|
| S1a–f · Corpus, molecular composition and method mentions | `Literature_Mining/molecule_extraction/results/doi_stats/doi_dist_years.csv` and `doi_dist_journals.csv` report candidate DOI counts. `Literature_Mining/insight_mining/results/electrolyte/processed/electrolyte_summary.json` and `Literature_Mining/insight_mining/results/ml/processed/ml_summary.json` provide descriptor and ML-method mentions. `Molecular_Space_Definition/outputs/space_analysis/current_822/data/dataset_summary.json` and `Literature_Mining/molecule_extraction/results/clean_data_result/fluorinated_electrolytes_clean.csv` provide the structural families and roles. The union carrying any role outside the five named categories contains 78 molecules. |
| S2 · Representation metrics | The Fig. 2b worksheet gives all five metrics on their original scales. `Molecular_Space_Definition/outputs/space_analysis/current_822/data/quality_assessment/method_quality_summary.csv` provides the four clustering metrics. For the two-dimensional UMAP projections used for trustworthiness (Supplementary Table S1), values at k = 15 are averaged over three seeds. |
| S3a,b · Growth and occupancy of the expanded space | `Molecular_Space_Definition/outputs/space_analysis/current_822/data/method_summary.json` and the staged-generation manifests provide counts. `Molecular_Space_Generation/outputs/staged_generation_20k_current822/figures/stage_10_fixed_reference_evolution/fixed_reference_stage_points.csv` supplies fixed final coordinates and entry stages. See `Molecular_Space_Generation/src/plot_fixed_reference_stage_evolution.py` and Table S2. |
| S4 · Pilot shortlist | `V/results/comparisons/expert_review/data/scores.csv` and `V/results/first_round/expert_review/`. Structures use copied SMILES and library IDs. Table S5 gives the practical-score weights. |
| S5 · Li‖Cu voltage profiles | `V/data/experimental/representative_cells.csv`, `protocol.csv` and `hf_manifest.csv`. The HF trace `li_cu.csv.gz` contains the selected cells. The Aurbach current is 0.573 mA (0.30 mA cm⁻²). |
| S6 · Li‖NCM811 full-cell cycling | `V/data/experimental/traces/cycling.csv`, `V/data/experimental/representative_cells.csv`, `endpoints.csv` and `si_cycle_display.csv`. The display-tail omission is recorded separately from endpoint calculations. |
| S7 · Li‖Li polarisation | `V/data/experimental/endpoints.csv`, `polarization_steps.csv`, `protocol.csv` and `hf_manifest.csv`. The HF trace `li_li.csv.gz` contains the voltage profiles. The step-4 endpoint uses [28.5, 30.0) h at 0.4 mA cm⁻² (0.764 mA). |
| S8 · Floating-current profiles | `V/data/experimental/traces/floating_voltage_reference.csv`, `V/data/experimental/representative_cells.csv`, `protocol.csv` and `hf_manifest.csv`. The HF trace `floating.csv.gz` and the selection metadata provide current profiles and per-trace windows. |
| S9 · Expert explanation ratings | `V/data/source_data/supplementary/S09_explanation_ratings.csv` provides the 24 plotted means. Each mean averages the two experts within each candidate–model set and then averages the five complete sets. Table S6 gives individual ratings and exact means. |
| S10a–f · Nominations under the four feedback conditions | `V/results/second_round/rankings/model_prompt_top20.csv`, `V/results/second_round/summary.json` and `V/results/comparisons/expert_review/data/space.csv` provide model-level nominations, counts and reference coordinates. Table S7 gives union and consensus counts. |
| S11 · Feedback shortlist | `V/results/comparisons/expert_review/data/top20.csv` and `V/results/second_round/expert_review/p4_molecule_review.csv`. Structures use copied SMILES and library IDs. |
| S12a–c · Full-cell lifetime, late retention and rank sensitivity | `V/data/experimental/endpoints.csv`, `C80.csv`, `traces/cycling.csv`, `scores.csv`, `normalized.csv` and `sensitivity.csv`. C80 retains censoring and unavailable R100 values remain empty. Endpoint omission retains the main scaling. Fixed- and best-concentration comparisons recalculate it. |
| S13 · SEM after Li plating | Supplementary Data `02_Microscopy/image_index.csv` maps the SEM and EDS images for S13–S16 and S18–S19. SEM images after 5 h and 10 h of deposition for BE, F027 and P031. The Fig. 5 archive includes source metadata for the main-figure subset. |
| S14 · SEM after Li stripping and cycling | Supplementary Data SEM images after the first strip and two complete cycles. The Fig. 5 archive includes source metadata for the main-figure subset. |
| S15 · EDS maps of plated Li | Supplementary Data SEM images, elemental maps and atomic concentrations after 5 h and 10 h of deposition. |
| S16 · EDS maps after Li stripping and cycling | Supplementary Data SEM images, elemental maps and atomic concentrations after the first strip and two complete cycles. |
| S17 · Electrode XPS surveys | Supplementary Data `03_Characterisation_and_pouches/xps_spectra.csv` includes the Li and NCM811 survey spectra. The Fig. 5 archive gives acquisition settings in `xps_acquisition.csv`, atomic concentrations and core-level spectra. |
| S18 · Electrode SEM after full-cell cycling | Supplementary Data Li and NCM811 SEM images after 20 cycles at 1C between 3.0 and 4.7 V. |
| S19 · Electrode EDS after full-cell cycling | Supplementary Data elemental maps and atomic concentrations for Li and NCM811 electrodes after 20 cycles. |
| S20 · NCM811 diffraction after cycling | `xrd_full_spectra.csv` and `xrd_window_positions.csv` in the Fig. 5 archive. Patterns include fresh NCM811 and electrodes recovered after 20 cycles. |
| S21 · NCM811 F 1s spectra | `f1s_NCM811_curves.csv` and `F1s_components.csv` in the Fig. 5 archive. |
| S22 · Electrode O 1s spectra | `O1s_curves.csv` and `O1s_components.csv` in the Fig. 5 archive. |
| S23 · Electrode C 1s spectra | `C1s_curves.csv` and `C1s_components.csv` in the Fig. 5 archive. |
| S24 · 14 Ah Li‖Ni95 pouch-cell cycling | `si_large_pouch_cycles.csv` in the Fig. 5 archive gives discharge capacities and Coulombic efficiencies for P031 and F027. See Table S12 for cell specifications. |
| S25 · Pouch-cell comparison | `pouch_benchmark.csv` in the Fig. 5 archive links both 14 Ah formulations and 18 literature records to Table S13. Use `fig_s25_specific_energy_Wh_per_kg` for the plotted values. |
| S26a–f · Blind categorical calls and endpoint ordering | `V/results/committee/blind/A2_cells.csv`, `A2_categorical.csv`, `A2_descriptor_baselines.csv`, `A2_scores.json` and `A2_ordinal.csv`. Measured endpoint comparisons are in `V/results/third_round/F6_evidence_pairs.csv`. Rank 1 indicates the greatest benefit, and ties use average ranks. |
| S27 · Free-molecule and Li⁺-complex frontier orbitals | `V/data/validation/dft_summary_tested.csv`, `dft/orbitals.csv` and `dft/actual_method_routes.csv`. Data2 contains optimised coordinates. Selected calculation logs are in HF. The plotted isosurfaces use ±0.04 atomic units. |
| S28 · Li⁺ coordination and association | `V/data/validation/dft_summary_tested.csv`, `dft/cp_binding.csv` and `dft/coordinate_index.csv`. Counterpoise association energies include fragment deformation. |
| S29 · First-electron structure and defluorination | `V/data/validation/dft/first_electron_bonds.csv` and `dft/net_defluorination.csv`. Data2 contains bond lengths and defluorination energies. |
| S30 · Final-frame solvation snapshots | `V/data/validation/md_summary.csv`, `md/systems.csv`, `md/forcefield_sources.csv` and `md/ion_parameters.csv`. Supplementary Data `07_MD/Fig_S30_MD_final_frames/` provides the structures and topologies. |
| S31 · Solvent oxygen RDFs | `V/data/validation/md/rdf_curves.csv`. Li⁺ pairs with carbonyl O of EC, EMC and DMC. Left panels show `g(r)` and right panels show cumulative selected-atom counts `n(r)`. Convert data distances from nm to Å by multiplying by 10. |
| S32 · Additive coordination-atom RDFs | `V/data/validation/md/rdf_curves.csv` and `md/site_definitions.csv`. The donor sites are carbonyl O for seven additives, all O for P016 and N for F034. |
| S33 · PF₆⁻ atom RDFs | `V/data/validation/md/rdf_curves.csv` and `md/site_definitions.csv`. Separate Li⁺–F and Li⁺–P pairs supply `g(r)` and `n(r)`. |
| S34 · Additive enrichment and time blocks | `V/data/validation/md_summary.csv`, `md/time_blocks.csv`, `md/enrichment.csv`, `md/first_shell.csv` and `md/systems.csv`. Time blocks describe variation within the one trajectory per composition. |
| S35 · Evidence–endpoint associations | `V/results/third_round/F6_evidence_pairs.csv` and `F6_heatmap.csv`, with `V/data/experimental/endpoints.csv`. Spearman correlations use nine measured additives and specified benefit directions. See Table S28. |
| S36a–g · Nomination composition, HOMO distributions and model support | `V/results/third_round/composition/composition.csv`, `molecule_checks.csv` and `rankings/rankings.csv` for a–f. `V/results/third_round/rankings/model_support.csv` and `V/data/validation/paper_source/S32_source.csv` give g, with open circles for the Feedback prompt and filled diamonds for the Mechanism-guided prompt. `score_heatmap_source.csv` and Data4 provide raw model scores. |
| S37 · Library frontier orbital energies of tested additives | `V/results/third_round/F6_evidence_pairs.csv` contains the library HOMO and LUMO energies. Fig. S27 gives the separate validation DFT energies. |
| S38a–c · Untested priority structures and redox map | `V/results/third_round/anhydride_signature_candidates.csv` and `rankings/rankings.csv` identify the a–b structures. `V/data/validation/dft_summary_prospective.csv`, `paper_source/S35_source.csv` and `paper_source/S35_membership_source.csv` provide the c data. `V/results/third_round/F6_evidence_pairs.csv` supplies tested-additive CE class and median R80. Table S31 gives candidate DFT values and Table S32 lists the structures in a–b. |
| S39a–c · Randomness test of stage-1 expansion | Supplementary Note 13 and Table S34 compare the reported run with two tests on the fixed literature reference. See `08_Randomness_tests/expansion_projection.csv` and `expansion_selected_molecules.csv` in the Supplementary Data. |

## Supplementary tables

| Table | Subject and data location |
|---|---|
| S1 | Settings for ten-dimensional UMAP, HDBSCAN clustering and the two-dimensional UMAP projections used for trustworthiness (Supplementary Table S1). `Molecular_Space_Definition/outputs/space_analysis/current_822/data/method_summary.json` records the archived clustering runs. |
| S2 | Stage additions in the SI and `Molecular_Space_Generation/outputs/staged_generation_20k_current822/space_inputs/` |
| S3 | Feedback-screen model and sampling settings in the SI, with `V/results/second_round/manifest.json` |
| S4 | Feedback prompt and ablations, as linked in the paper terms above |
| S5 | Expert assessment and practical scores in the SI and `V/results/comparisons/expert_review/` |
| S6 | Individual explanation ratings and exact means in the SI |
| S7 | Feedback nomination counts in `V/results/second_round/summary.json` and `consensus/` |
| S8 | Concentration-specific endpoints in `V/data/experimental/endpoints.csv` |
| S9 | Concentration-median endpoints and composite scores in `V/data/experimental/scores.csv` and `normalized.csv` |
| S10 | Test conditions in `V/data/experimental/protocol.csv` |
| S11 | Sensitivity ranks in `V/data/experimental/sensitivity.csv` |
| S12 | Specifications of the 1.5 Ah and 14 Ah cells in the SI. The Fig. 5 archive README gives the 14 Ah cell masses and discharge energies for panel g. |
| S13 | Pouch-cell literature comparison in Fig. S25. See `pouch_benchmark.csv` in the Fig. 5 archive for cell conditions, source locations and DOIs. |
| S14 | Tested-additive computed descriptors in `V/results/third_round/F6_evidence_pairs.csv` |
| S15 | Redox potentials and association energies in `V/data/validation/dft_summary_tested.csv`, `dft/cp_binding.csv` and Data2 |
| S16 | MD system compositions in `V/data/validation/md/systems.csv` and Data3 |
| S17 | First-shell molecule statistics in `V/data/validation/md/first_shell.csv` and Data3 |
| S18 | Categorical blind accuracy and baseline classes in `V/results/committee/blind/A2_scores.json` and `A2_categorical.csv` |
| S19 | Per-molecule flags and similarities in Supplementary Data `04_Molecular_space/Table_S19_Nomination_pool_molecules.csv`, with nomination composition in `V/results/third_round/composition/composition.csv` |
| S20 | Experimental feedback in `V/results/committee/evidence/feedback_records.json` and Data4 |
| S21–S22 | Decisions on 31 proposals in the SI, Data4 and committee records |
| S23 | Consolidated rules in `V/results/committee/evidence/rules.json` and Data4 |
| S24 | Exploratory associations in the SI and Data4, with `V/results/committee/evidence/lessons_mapping.csv` |
| S25 | Model-matched scores in `V/results/third_round/tested_scores.csv` and Data4 |
| S26–S27 | Primary and availability-independent top-20 composition in `V/results/third_round/composition/composition.csv` and Data4 |
| S28 | Evidence–endpoint Spearman correlations and rule references in `V/results/third_round/F6_heatmap.csv` and Data4 |
| S29–S30 | Primary and availability-independent rationale references in `V/results/third_round/rationale_references.csv` and Data4 |
| S31 | Prospective DFT results in `V/data/validation/dft_summary_prospective.csv` and Data2 |
| S32 | Untested consensus and orbital-reference anhydrides in `V/results/third_round/anhydride_signature_candidates.csv` and `rankings/rankings.csv` |
| S33 | Experimentally anchored design routes in the SI, with related rules in `V/results/committee/evidence/rules.json` |
| S34 | Stage-1 expansion on the fixed reference, with the reported run and two tests in Note 13 and Fig. S39. |
| S35 | Blind predictions and evidence review across the reported run and both tests in Note 13. The randomness tests end at prompt editing. |

## Rebuild numerical analysis

From the repository root with Python 3.11 or later:

```powershell
python LLM_Virtual_Screening/scripts/rebuild_public_analysis.py --out analysis-output
```

The script uses the Python standard library, checks input hashes and writes
seven tables. They include 1,535 model-support records, nine tested DFT rows,
28 MD systems and four plot-data tables. `S32_source.csv` supplies the nine
tested-additive rows for Fig. S36g. `S35_source.csv` and
`S35_membership_source.csv` supply 22 points and 14 prospective set memberships
for Fig. S38c. `score_heatmap_source.csv` contains 45 paired-score rows. The
script compares the four plot-data tables with their references at an absolute
numeric tolerance of 1e-12. Use an output directory separate from the published
inputs.

`V/scripts/build_paper_source_data.mjs` creates the Source Data workbooks from
the panel CSVs and workbook specification. `V/scripts/verify_paper_source_data.py`
checks the saved workbooks, CSVs and external-asset inventory. See
[Source Data commands](source_data.md#rebuild-the-workbooks).
