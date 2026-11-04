# Paper reproduction map

This guide maps the paper's figure subjects to numerical inputs and processing
code. Paths below are relative to the repository root; `V` denotes
`LLM_Virtual_Screening`. Figure artwork is retained by the authors. Numerical
Source Data and the underlying workflow tables are distributed as follows.
Short filenames in a table row refer to the same data package as its full paths.

## Data locations

| Location | Contents |
|---|---|
| Git | Source Data workbooks and panel CSVs; experimental identities, endpoints and cycling; DFT/MD summaries; screening and committee tables; prompts and scripts |
| [Hugging Face dataset](https://huggingface.co/datasets/AI4QC/FLEX-Literature) | Frozen prompt batches, accepted model replies and committee records, selected DFT structures/logs, MD inputs/analyses, and dense selected electrochemical traces |
| Authors | Original electrochemical workbooks, Origin files and acquisition PDFs, retained by the authors and available on request; figure artwork |

[The HF inventory](hf_release_manifest.csv) identifies remote objects and archive
members. `V/data/experimental/hf_manifest.csv` supplies the trace download URLs,
revisions, sizes and SHA-256 hashes. The dataset is private and requires access.

## Paper terms and repository names

| Paper term | Repository files and definition |
|---|---|
| Pilot screening | `V/results/first_round/`; prompt `V/prompts/li_metal_additive_v006.jsonl`. The five model Top20 lists form a deduplicated pool of 75 candidates. |
| Feedback-guided screening, P1-P4 | `V/results/second_round/`; prompts `V/prompts/li_metal_additive_v007_p1.jsonl` through `li_metal_additive_v007_p4.jsonl`. P1 adds a positive case, P2 contrasting outcomes, P3 reviewed insights and P4 testable hypotheses. |
| P4 expert review | `V/results/second_round/expert_review/` contains the 74-candidate union; `V/results/comparisons/expert_review/` compares it with the pilot pool. Human reviewers use `reviewer1` through `reviewer5`. |
| Committee blind assessment | `V/results/committee/blind/` contains categorical and ordinal predictions, measured comparisons and descriptor baselines. Committee member IDs are separate from human reviewer IDs. |
| Committee evidence review | `V/results/committee/evidence/` contains rules, feedback records and their disposition; prompts are in `V/prompts/committee/`. |
| P5 screening | `V/results/third_round/`; prompt `V/prompts/li_metal_additive_v009_p6.json`. Paper P5 corresponds to the prompt identifier `li_metal_additive_v009_p6`. |
| P4-to-P5 selection analysis | `V/results/third_round/rankings/`, `composition/composition.csv`, `molecule_checks.csv` and `tested_scores.csv`. Composition excludes tested identities after selection, without replacement. Missing scores remain empty. |
| Prospective DFT sets A/B/C | `V/data/validation/dft_summary_prospective.csv`. A is untested P5 consensus, B untested P4 consensus and C orbital-signature anhydrides. Fourteen set entries represent thirteen unique molecules; VS_C01909 belongs to A and B. |
| Experimental additives | `V/data/experimental/identities.csv`, `endpoints.csv` and `representative_cells.csv` connect B031/B034/B016 and six R2 additives to concentrations, structures and selected cells, including BE. |

Campaign manifests and `V/results/third_round/model_settings.json` give the model
IDs, sampling parameters and response-selection rules for their respective
campaigns.

## Main figures

The four Source Data workbooks contain 24 panel worksheets. Their panel CSVs are
under `V/data/source_data/panels/`; [source_data.md](source_data.md) lists the
worksheets, dimensions, units and workbook commands.

| Figure / subject | Numerical inputs | Processing code |
|---|---|---|
| F1, workflow | Module workflows described in the repository README and the F2-F6 rows below; schematic artwork retained by the authors | Module entry points in their READMEs |
| F2, molecular-space definition and expansion | `V/data/source_data/SourceData_Figure2.xlsx`; `F2_b_projection.csv` through `F2_f_expanded_space.csv` in the panel directory | `Molecular_Space_Definition/scripts/redraw_published_projection_figures.py`; `Molecular_Space_Generation/src/plot_fixed_reference_stage_evolution.py`; workbook builder below |
| F3, feedback-guided screening | `V/data/source_data/SourceData_Figure3.xlsx`; `V/results/first_round/`, `V/results/second_round/` and `V/results/comparisons/expert_review/`; `V/data/experimental/` | Workbook builder below; module analysis commands |
| F4, four-endpoint experiments | `V/data/source_data/SourceData_Figure4.xlsx`; `V/data/experimental/` endpoint, selection and cycling tables; dense traces listed in its `hf_manifest.csv` | Workbook builder and saved-file verifier below |
| F5, lead-electrolyte evaluation | Figure artwork retained by the authors | Author-prepared artwork |
| F6, evidence review and design | `V/data/source_data/SourceData_Figure6.xlsx`; `V/results/committee/`, `V/results/third_round/` and `V/data/validation/` | `V/scripts/rebuild_public_analysis.py`; workbook builder below |

Overall score: equal-weight mean of the five min–max-normalised direct metrics
(Fig. 2 legend). The largest-cluster-fraction metric uses the reversed direction.

## Supplementary figures

The 34 supplementary figure labels below follow the final SI. Repository file
basenames are retained as data identifiers. Figures S21-S29 contain the
computational evidence, and Table S26 lists the A/B/C candidate DFT results.

| Figure / subject | Inputs | Processing / definitions |
|---|---|---|
| S01, corpus and descriptor mentions | `Literature_Mining/molecule_extraction/results/doi_stats/doi_dist_years.csv`; `Literature_Mining/insight_mining/results/electrolyte/processed/electrolyte_summary.json` | `Literature_Mining/molecule_extraction/scripts/analyze_doi_distribution.py`; tabulated counts |
| S02, journal counts | `Literature_Mining/molecule_extraction/results/doi_stats/doi_dist_journals.csv` | `Literature_Mining/molecule_extraction/scripts/analyze_doi_distribution.py` |
| S03, structural families | `Molecular_Space_Definition/outputs/space_analysis/current_822/data/dataset_summary.json`; `Literature_Mining/molecule_extraction/results/clean_data_result/fluorinated_electrolytes_clean.csv` | `Molecular_Space_Definition/src/common/chemistry_utils.py`, `classify_electrolyte_family` |
| S04, reported roles | Same clean seed table and dataset summary as S03; `roles` and `role_counts` | Other reported role = 78, the direct union in the source data |
| S05, ML-method mentions | `Literature_Mining/insight_mining/results/ml/processed/ml_summary.json`, `algorithms` | `Literature_Mining/insight_mining/analysis/scripts/01_ml_data_summary.py`; raw method-mention counts |
| S06, representation metrics | `V/data/source_data/panels/F2_e_direct_metrics.csv`; `Molecular_Space_Definition/outputs/space_analysis/current_822/data/quality_assessment/method_quality_summary.csv` | Workbook formulas defined in `V/data/source_data/workbook_spec.json` |
| S07, molecular/cluster growth | `Molecular_Space_Definition/outputs/space_analysis/current_822/data/method_summary.json` and stage summaries through `stage_10_expanded_24327` | SMILES Transformer stage counts |
| S08, fixed-coordinate expansion | `Molecular_Space_Generation/outputs/staged_generation_20k_current822/figures/stage_10_fixed_reference_evolution/fixed_reference_stage_points.csv` | `Molecular_Space_Generation/src/plot_fixed_reference_stage_evolution.py`; cumulative entry stages on fixed final coordinates |
| S09, pilot shortlist structures | `V/results/comparisons/expert_review/data/scores.csv`; `V/results/first_round/expert_review/` | Candidate IDs and copied SMILES identify structures |
| S10, Aurbach voltage profiles | `V/data/experimental/representative_cells.csv`, `protocol.csv` and `hf_manifest.csv`; HF trace `li_cu.csv.gz` | Saved-file verifier below; paper-selected Li-Cu cells |
| S11, Li-Li polarisation | `V/data/experimental/endpoints.csv`, `polarization_steps.csv`, `protocol.csv` and `hf_manifest.csv`; HF trace `li_li.csv.gz` | 0.5 mA cm^-2 interval [28.5, 30.0) h |
| S12, floating-current profiles | `V/data/experimental/traces/floating_voltage_reference.csv`, `representative_cells.csv`, `protocol.csv` and `hf_manifest.csv`; HF trace `floating.csv.gz` | Per-trace voltage stages and time windows |
| S13, full-cell cycling | `V/data/experimental/traces/cycling.csv`, `representative_cells.csv`, `endpoints.csv` and `si_cycle_display.csv` | Display-tail omission is recorded separately from endpoint calculation |
| S14, individual explanation ratings | `V/data/source_data/panels/F3_d_ratings.csv`; `V/results/second_round/expert_review/` | Six rating dimensions; evaluator means in the F3d panel table |
| S15, P1-P4 candidate nominations | `V/results/second_round/rankings/model_prompt_top20.csv`; `V/results/comparisons/expert_review/data/space.csv` | Per-model, per-prompt Top20 lists and reference coordinates |
| S16, feedback-guided shortlist structures | `V/results/comparisons/expert_review/data/top20.csv`; `V/results/second_round/expert_review/p4_molecule_review.csv` | Candidate IDs and copied SMILES identify structures |
| S17, lifetime and late retention | `V/data/experimental/endpoints.csv`, `C80.csv` and `traces/cycling.csv` | C80 includes censoring; unavailable R100 values remain empty |
| S18, ranking sensitivity | `V/data/experimental/scores.csv`, `normalized.csv` and `sensitivity.csv` | Endpoint omission retains the main normalization; fixed/best-concentration comparisons recalculate normalization |
| S19, committee categorical accuracy | `V/results/committee/blind/A2_cells.csv`, `A2_categorical.csv`, `A2_descriptor_baselines.csv` and `A2_scores.json` | Categorical predictions and measured endpoint classes |
| S20, blind and measured endpoint ordering | `V/results/committee/blind/A2_ordinal.csv`; `V/results/third_round/F6_heatmap.csv` and `F6_evidence_pairs.csv` | Ties use average ranks; endpoint benefit directions are specified in the tables |
| S21, free/complex orbital energies and isosurfaces | `V/data/validation/dft_summary_tested.csv` and `dft/orbitals.csv`; DFT structures/logs in HF; orbital artwork retained by the authors | B3LYP-D3(BJ)/6-311+G(d,p), SMD acetone; orbital energies in eV and isosurfaces at +/-0.04 atomic units; `dft/actual_method_routes.csv` supplies calculation routes |
| S22, Li coordination and association | `V/data/validation/dft_summary_tested.csv`, `dft/cp_binding.csv` and `dft/coordinate_index.csv`; structures in HF | Counterpoise association energies include fragment deformation |
| S23, first-electron response / defluorination | `V/data/validation/dft/first_electron_bonds.csv` and `dft/net_defluorination.csv`; structures in HF | Optimised one-electron endpoints include coupled-cleavage products |
| S24, final-frame solvation snapshots | `V/data/validation/md_summary.csv`, `md/systems.csv`, `md/forcefield_sources.csv` and `md/ion_parameters.csv`; MD records in HF | Snapshots illustrate the reported configurations; contact statistics use RDF/coordination tables |
| S25, EC/EMC/DMC solvent-oxygen RDF | `V/data/validation/md/rdf_curves.csv`; MD analyses in HF | Carbonyl O pairs for EC, EMC and DMC; left g(r), right cumulative selected-atom count n(r); distances in nm are displayed in Angstrom using a factor of 10 |
| S26, additive coordination-atom RDF | `V/data/validation/md/rdf_curves.csv` and `md/site_definitions.csv` | Carbonyl O for seven additives, all O for B016 and N for R2-034; left g(r), right cumulative selected-atom count n(r) |
| S27, PF6 F/P RDF | `V/data/validation/md/rdf_curves.csv` and `md/site_definitions.csv` | Separate F and P pairs; left g(r), right cumulative selected-atom count n(r) |
| S28, enrichment and time blocks | `V/data/validation/md_summary.csv`; `md/time_blocks.csv`, `md/enrichment.csv`, `md/first_shell.csv` and `md/systems.csv` | One trajectory per composition; time blocks describe within-trajectory variation |
| S29, computational/experimental associations | `V/results/third_round/F6_evidence_pairs.csv` and `F6_heatmap.csv`; `V/data/experimental/endpoints.csv` | Spearman correlations across nine measured additives with specified benefit directions |
| S30, untested nomination composition / HOMO | `V/results/third_round/composition/composition.csv`, `molecule_checks.csv` and `rankings/rankings.csv` | Tested identities are excluded without replacement; primary and availability-independent lists are separate |
| S31, model support for tested additives | `V/results/third_round/rankings/model_support.csv`; `V/data/validation/paper_source/S32_source.csv` | Number of models selecting each additive in the primary Top20: P4 open circles, P5 filled diamonds; raw scores are in Supplementary Data 4 and `V/data/validation/paper_source/score_heatmap_source.csv` |
| S32, library orbital energies of tested additives | `V/results/third_round/F6_evidence_pairs.csv` | Library HOMO/LUMO values; validation orbital values are in the separate DFT summary |
| S33, untested consensus / signature structures | `V/results/third_round/anhydride_signature_candidates.csv`, `rankings/rankings.csv`; `V/data/validation/dft_summary_prospective.csv` | Five P5 consensus candidates and three signature anhydrides; thresholds use full-precision library orbitals |
| S34, A/B/C DFT redox map | `V/data/validation/dft_summary_prospective.csv`; `V/data/validation/paper_source/S35_source.csv` and `V/data/validation/paper_source/S35_membership_source.csv`; `V/results/third_round/F6_evidence_pairs.csv` | EC-relative redox values; tested-additive colours use CE class and areas use median R80; rings mark reduction bond cleavage. Fourteen A/B/C memberships represent thirteen molecules; candidate values are in Table S26 |

## Rebuild numerical analysis

From the repository root with Python >=3.11:

```powershell
python LLM_Virtual_Screening/scripts/rebuild_public_analysis.py --out analysis-output
```

The script uses the Python standard library. It checks input hashes and writes
seven tables: `model_support.csv`, `dft_summary_tested.csv`, `md_summary.csv`,
`S32_source.csv`, `S35_source.csv`, `S35_membership_source.csv` and
`score_heatmap_source.csv`. These contain respectively 1,535 support records,
nine tested DFT rows, 28 MD systems, nine tested-additive support rows,
22 redox-map points, 14 prospective set memberships and 45 paired-score rows.
`S32_source.csv` supplies Fig. S31. `S35_source.csv` and
`S35_membership_source.csv` supply Fig. S34; `dft_summary_prospective.csv`
supplies Table S26. The paired-score table accompanies Supplementary Data 4.
The four plot-data tables are compared with the supplied references at absolute
numeric tolerance 1e-12. Choose an output directory separate from the published
input directories.

`V/scripts/build_paper_source_data.mjs` creates the four Source Data workbooks
from the public panel CSVs and workbook specification.
`V/scripts/verify_paper_source_data.py` checks the saved workbooks, CSVs and
external-asset inventory. Installation and invocation are documented in
[source_data.md](source_data.md). DFT/MD settings are tabulated in
`V/data/validation/dft/actual_method_routes.csv` and the MD method tables.
