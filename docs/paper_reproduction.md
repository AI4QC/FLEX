# Paper reproduction map

Closeout implementation map, updated 2026-11-04. This document maps the maintained
manuscript to prepared public numerical source data and the historical figure sources.
The public tables can be inspected and rebuilt without the external manuscript
workspace. Historical layout sources remain local where indicated; they do not
establish an exact rebuild of the final manual figure layouts.

## Location and version conventions

`R` is this repository root and `V` is `R/LLM_Virtual_Screening`.
`M` is the external maintained manuscript workspace (`manuscript` in provenance),
and `F` is the external figure workspace (`paper_figures` in provenance).
They are logical source identifiers, not bundled directories or absolute paths.
`O` identifies the local-only accepted committee/P5 workspace
`roundtable/official_v2`; `D` and `MD` identify the local-only historical
`paper_figures/work/F6/si/calculation/dft` and `md` sources. These historical
sources are not required for the public CSV analysis rebuild.

The evidence columns below retain historical source locators for traceability.
The repository-destination columns name the implemented public inputs. Paths
under `F`, `M`, `O`, `D` and `MD` are local-only unless a corresponding prepared public
path is explicitly listed. Public provenance uses logical source IDs and hashes.

Main-figure numbering follows `M/sections/1_Introduction.tex` and
`M/sections/3_Results.tex`. The mapping below retains the last checked 35-figure manuscript snapshot,
including its semantic labels. The author-approved final SI has 34 figures: omit
the standalone old S22, shift old S23-S34 to S22-S33, keep support-only old S32
as S31, and append the ABC redox map as S34. After the writing window confirms
the merged manuscript, `F/final/si/renumbering.csv` and the finalized labels will
be applied in a separate commit to the same PR. This pending mapping update
does not require renaming frozen numerical source files. Old working names
are retained below because file basenames alone do not identify a paper figure.
Current main figures are manually edited PowerPoint masters. Historical scripts
and numerical sources do not reproduce every subsequent manual layout edit.

**Pending writing-window numbering update:** the inspected `F/final/si/si_map.csv` contains
33 figures. It omits the standalone neutral-orbital plate and has shifted numbers
after S21; it also predates S35. Its `S32.pdf` denotes library orbital energies,
whereas manuscript S32 denotes model support. Use the semantic mapping below,
not a same-number copy. S01-S18 match this package. S19-S21 also match; later
rows explicitly identify the differing working/package IDs. The final 34-figure mapping will replace this snapshot after manuscript merge.

## Paper terms and repository names

| Paper term | Existing internal name and evidence | Public repository destination / interpretation |
|---|---|---|
| Pilot screening | `V/results/first_round/`; pilot expert scores also feed `V/results/comparisons/expert_review/data/scores.csv`. Baseline prompt files include `V/prompts/li_metal_additive_v006.jsonl` and `li_metal_additive_v007_p0.jsonl`; these are distinct records, not interchangeable versions. | Retain `first_round`; do not rename historical files or equate every P0 record with the original pilot campaign. |
| Feedback-guided screening, P1-P4 | `V/prompts/li_metal_additive_v007_p1.jsonl` through `v007_p4.jsonl`; `V/results/second_round/` and its `manifest.json`. | Retain `second_round`. P1 adds a positive case, P2 adds contrasting outcomes, P3 adds reviewed insights, and P4 requests testable hypotheses. |
| P4 review pool | `V/results/second_round/expert_review/`; combined analysis in `V/results/comparisons/expert_review/`. | Preserve the existing 74-candidate P4 pool and 75-candidate pilot comparison. The 20-candidate lists are per model; the review pools are deduplicated unions. |
| Committee blind assessment | `O/A/A2_cells.csv`, `A2_categorical.csv`, `A2_ordinal.csv`; frozen prediction and scoring records remain in `O/A/`. | Released `V/results/committee/blind/` contains A2 cells, categorical/ordinal summaries, descriptor baselines and scores. `V/prompts/committee/` contains accepted prompt bindings. Human IDs are reviewer1-reviewer5; committee member IDs are a separate scheme. |
| Committee evidence review | Accepted `O/B/B_results.json`, `B_lock.json`; current rule/feedback records in `O/C1/`. | Released `V/results/committee/evidence/{rules.json,audit_summary.json,feedback_records.json,lessons_mapping.csv,P5.schema.json}` separates retained rules, exploratory associations, and rejected or withdrawn proposals. |
| P5, full-library screening after four-endpoint feedback | **Paper P5 = internal P6 = `li_metal_additive_v009_p6`.** Actual frozen prompt: `O/C1/P5_editorial_draft.json`; freeze: `O/C1/freeze_c2.json`; completed accepted-output campaign: `O/C2/`. `P5_draft.json` is an earlier preparation draft. | Released `V/prompts/li_metal_additive_v009_p6.json` preserves the exact accepted JSON object and internal version string. Its extension reflects the actual object format. It is not a JSONL reconstruction or the earlier draft. |
| P4-to-P5 selection analysis | `O/C3/rankings.csv`, `composition.csv`, `molecule_checks.csv`, `tested_scores.csv`, `report.json`, `provenance.json`. | Released `V/results/third_round/` with `rankings/rankings.csv`, `rankings/model_support.csv`, `composition/composition.csv`, `availability.csv`, accepted-campaign and provenance tables. Exclude tested identities from composition after selection, without replacement; keep missing scores missing. |
| Prospective DFT sets A/B/C | A = untested P5 consensus, B = untested P4 consensus, C = orbital-signature anhydrides. Current full-precision accepted assembly: `R/.local/validation_hpc/v43/explainability/roundtable/work/C3/round3_dft/validation_20261103/results.csv` and `results.json`; table in `M/si.tex`. | Released `V/data/validation/dft_summary_prospective.csv` and `paper_source/{S35_source.csv,S35_membership_source.csv}`. Fourteen set entries represent thirteen unique molecules because VS_C01909 belongs to both A and B. These are computed priorities, not measured electrolyte performance. |
| Experimental pilot / feedback-guided additives | B031/B034/B016 and six R2 identities; concentration and exact candidate-ID/SMILES mappings in `F/work/F4/data/identities.json` and the endpoint source records. | Released `V/data/experimental/identities.csv`, `endpoints.csv`, `representative_cells.csv` and `traces/`, including the shared BE and paper-selected cells. Original experimental workbooks/internal PDFs remain at the canonical local archive declared in `V/data/experimental/provenance.json`. |

Model names, provider IDs, sampling exceptions and accepted-response policies
must come from the original campaign manifests and receipt audit. The later
committee/P5 model set must not be silently substituted for the earlier P1-P4
set. The manuscript describes both stages separately. A committee member ID is
not a human-reviewer ID; neither numbering scheme establishes the other.

## Main figures

Every current main-figure layout master is `F/work/Fn/Figuren.pptx`; its local
exports are `F/work/Fn/export/Figuren.pdf` and `.png`. The maintained paper uses
`M/figures/main/Figuren.pdf`. `F/docs/figures.csv` records master/export hashes.
All six figures have a panel inventory at `F/work/Fn/panels/index.csv` and a
component inventory at `F/work/Fn/assets/index.csv`.

| Paper figure | Actual evidence / source data | Existing script or layout source; reproduction limit | Public repository package / remaining limit |
|---|---|---|---|
| F1, workflow | Schematic; `F/work/F1/Figure1.pptx`, `F/source/assets/`, and the factual sources mapped for F2-F6. There is no experimental table underlying decorative artwork. | Native PPT shapes and preserved assets. `F/scripts/f1_refresh.py` and `f1_export.py` record bounded edits/export; historical whole-layout scripts under `F/_archive/20261023_layout/scripts/` omit later manual edits. | Existing public module workflows support the schematic. Native PPT artwork and manual assets remain local-only; decorative illustrations are not source measurements. |
| F2, molecular-space definition and expansion | `R/Molecular_Space_Definition/outputs/space_analysis/current_822/data/{ecfp/ecfp_projection.csv,gnn/gnn_projection.csv,st/smiles_transformer_projection.csv}`; `quality_assessment/method_quality_summary.csv`; `F/source/data/tables/representation.csv`; stage summaries and fixed coordinates in S07-S08. | `R/Molecular_Space_Definition/scripts/redraw_published_projection_figures.py`; `R/Molecular_Space_Generation/src/plot_fixed_reference_stage_evolution.py`; historical `F/_archive/20261023_layout/scripts/representation.py`; final composition is the PPT master. Preserve accepted coordinates, classifications and precision. | Existing space-definition/generation modules plus `V/data/source_data/SourceData_Figure2.xlsx` and `panels/F2_*.csv`. F2e exposes 15 direct metrics and an explicitly reconstructed equal-weight normalization; the original full-precision overall table is unavailable. Exact whole-layout reproduction is not established. |
| F3, feedback-guided screening | `F/source/data/tables/{scores.csv,top20.csv,space.csv,prompt_top20.csv}` and `F/source/data/ratings/{summary.csv,scores.csv,human.csv,combined.csv}`; `F/work/F4/data/{cycling.csv,pilot_feedback_summary.csv,pilot_feedback_counts.csv}`. `F/source/data/manifest.json` links historical snapshots to repository inputs. | `F/work/F3/panels/source/retention.py`, `F/scripts/f3_cycle.py`, `experimental_summary.py`; historical plotting/rating scripts are listed in `F/scripts/README.md`. The saved PPT includes later manual edits. | Existing `first_round/`, `second_round/` and comparisons with reviewer1-reviewer5; released `V/data/experimental/` and `V/data/source_data/{SourceData_Figure3.xlsx,panels/F3_*.csv}`. Source tables do not recreate final PPT edits. |
| F4, four-endpoint experiments | `F/work/F4/data/{conditions.csv,endpoints.csv,cycling.csv,scores.csv,normalized.csv,sensitivity.csv,cell_selection.csv,supplement_cell_selection.csv,supplement_20261025.csv}` plus selected trace arrays and indices mapped in S10-S13. | `F/scripts/{f4_ce.py,f4_polarization.py,f4_supplement.py,experimental_summary.py}` and `F/work/F4/panels/source/{ce_patch.py,supplement_patch.py}`. Import/patch scripts have recovery-point assumptions and can overwrite derived outputs; listing them is not a rerun instruction. | Git `V/data/experimental/` tables, English protocol and cycling; the three dense trace archives are uploaded private HF assets in `hf_manifest.csv`; `V/data/source_data/{SourceData_Figure4.xlsx,panels/F4_*.csv}`. Public exports preserve accepted endpoint calculations and display omissions. |
| F5, lead-electrolyte evaluation | **Entirely a placeholder.** `F/work/F5/notes.md` states that its synthetic values are not scientific observations. The paper caption explicitly says PLACEHOLDER. | `F/scripts/f5_revision.py` builds illustrative layout/curves. It cannot supply experimental evidence. | Exclude F5 synthetic data and unpublished pouch/SEM/XRD/XPS material from the scientific repository package. Replacement measurements and final caption remain unavailable. |
| F6, evidence review and design | `O/A/A2_{cells,categorical,ordinal}.csv`; `O/C3/{F6_evidence_pairs.csv,F6_heatmap.csv,composition.csv,molecule_checks.csv,rankings.csv,tested_scores.csv}`; `F/work/F6/data/{review,mentor,de,c3}/` source records; DFT/MD summaries in S21-S30. | `F/work/F6/scripts/{local_layout.py,local_export.py,design_window.py,update_supplement.py}` record local revisions; `F/work/F6/scripts/README.md` identifies historical entries that must not overwrite the current PPT. | Released `V/results/{committee,third_round}/`, `V/data/validation/` and `V/data/source_data/{SourceData_Figure6.xlsx,panels/F6_*.csv}`. `V/scripts/rebuild_public_analysis.py` reconstructs numerical support/redox tables, not the manual final layout. |

## Supplementary figures S01-S35

The paper figure path in every row is `M/figures/SI/Snn.pdf`. S01-S18 have
conservative style-only sources in `F/work/SI/current/Snn.pdf`, generated from
frozen PDFs by `F/work/SI/current/style.py`. This script preserves scientific
geometry; it does **not** regenerate numbers from the related tables below.
Its baseline hashes and historical names are in
`F/work/SI/current/manifest.json` and `F/work/SI/data/latex_reference.csv`.
The broader `F/docs/figure_sources.csv` includes older numbering and must be
interpreted through this table.

In the destination column, `existing` identifies retained module data and
`released` identifies the closeout exports now present in this checkout. Local
artwork and exact legacy layout gaps are stated separately from the public
numerical inputs. No row promises a final-layout rebuild from tables alone.

| Paper figure / subject | Actual data and provenance | Actual layout / script, including old working ID | Repository destination and remaining limit |
|---|---|---|---|
| S01, corpus and descriptor mentions | `R/Literature_Mining/molecule_extraction/results/doi_stats/doi_dist_years.csv`; `R/Literature_Mining/insight_mining/results/electrolyte/processed/electrolyte_summary.json`; per-value locators in `F/work/SI/data/S1_sources.csv`. | Current style source S01. `F/work/SI/scripts/pilot.py` records the related pilot; the frozen baseline is the current visual authority. | Existing literature outputs; standalone numerical-to-final-layout rebuild not established. |
| S02, journal counts | `R/Literature_Mining/molecule_extraction/results/doi_stats/doi_dist_journals.csv`. | Current style source S02; old `FigureS2-journals.png`. Related `R/Literature_Mining/molecule_extraction/scripts/analyze_doi_distribution.py` and results-directory `draw.py` make broader DOI summaries. | Existing literature data; original independent eight-bar layout script unavailable. Raster baseline is retained. |
| S03, structural families | `R/Molecular_Space_Definition/outputs/space_analysis/current_822/data/dataset_summary.json`, `family_counts`; original 822-row clean dataset in `R/Literature_Mining/molecule_extraction/results/clean_data_result/fluorinated_electrolytes_clean.csv`. | Current style source S03; old `FigureS2-2.png`; classification function `R/Molecular_Space_Definition/src/common/chemistry_utils.py::classify_electrolyte_family`. | Existing data/classifier; original independent bar-layout script unavailable. Preserve classification priority. |
| S04, reported roles | Same clean dataset, `roles`, and `dataset_summary.json`, `role_counts`; `F/docs/references/source_recovery.md` documents the discrepancy. | Current style source S04; old `FigureS2-4.png`. | Use **Other reported role = 78**, counted as the direct union in the source data. The plotting window is responsible for the approved redraw; this repository does not edit the figure. |
| S05, ML-method mentions | `R/Literature_Mining/insight_mining/results/ml/processed/ml_summary.json`, `algorithms`, with `ml_relevant_papers.csv/.jsonl`. | Current style source S05; old `FigureS2-3.png`; related `R/Literature_Mining/insight_mining/analysis/scripts/{01_ml_data_summary.py,02_ml_visualization.py}`. | Existing data; existing visualization normalizes aliases differently from the displayed raw counter. Exact original standalone layout unavailable. |
| S06, representation metrics | `F/source/data/tables/representation.csv`; `R/Molecular_Space_Definition/outputs/space_analysis/current_822/data/quality_assessment/method_quality_summary.csv`. | Current style source S06; related historical `F/_archive/20261023_layout/scripts/representation.py`. | Existing module metrics; some displayed values retain accepted printed precision. Historical script paths are not a portable current entry point. |
| S07, molecular/cluster growth | `R/Molecular_Space_Definition/outputs/space_analysis/current_822/data/method_summary.json` and corresponding summaries from `stage_01_expanded_2822` through `stage_10_expanded_24327`; use `smiles_transformer`. | Current style source S07; old `FigureS3-2.png`; stage-value trace in `F/work/SI/groups/A/data/S07.csv`. | Existing stage summaries; original dual-axis layout unavailable. No embedding or clustering refit is needed to recover the data. |
| S08, fixed-coordinate expansion | `R/Molecular_Space_Generation/outputs/staged_generation_20k_current822/figures/stage_10_fixed_reference_evolution/fixed_reference_stage_points.csv`; final `R/Molecular_Space_Definition/outputs/space_analysis/stage_10_expanded_24327/data/st/smiles_transformer_projection.csv`. | Current style source S08; old `FigureS3-3.png`; related `R/Molecular_Space_Generation/src/plot_fixed_reference_stage_evolution.py` generates a different layout. | Existing fixed coordinates; original six-panel layout unavailable. Use cumulative membership on the same final coordinates. |
| S09, pilot shortlist structures | `F/source/data/tables/scores.csv`; exact structure mapping `F/source/assets/structures/top20_sources.json`. | Current style source S09; related `F/final/si/source/vector/build.py` restores historical exact SVGs. | Existing pilot/comparison scores; reviewer1-reviewer5 fields are anonymized in the released first-round package. Current style pass does not rerender structures. |
| S10, Aurbach voltage profiles | `F/work/F4/data/{aurbach_trace_index.csv,aurbach_traces.npz,si_trace_index.csv,cell_selection.csv,supplement_cell_selection.csv}`. | Current style source S10; old `F/work/F4/si/vector/S17.pdf`; `F/scripts/f4_si.py`, `F/work/F4/si/vector/build.py`. | Git `V/data/experimental/{representative_cells.csv,protocol.csv,hf_manifest.csv}`; private HF (see `hf_manifest.csv`) `experimental/traces/li_cu.csv.gz`. Only actual paper-selected cells; not all raw workbook records. |
| S11, Li-Li polarisation | `F/work/F4/data/{si_trace_index.csv,traces.npz,polarization_steps.csv,polarization_method.json,cell_selection.csv}`. | Current style source S11; old working S19; `F/scripts/{f4_si.py,f4_polarization.py}`, `F/work/F4/si/vector/build.py`. | Git `V/data/experimental/{endpoints.csv,protocol.csv,polarization_steps.csv,hf_manifest.csv}`; private HF (see `hf_manifest.csv`) `experimental/traces/li_li.csv.gz`. Preserve the 0.5 mA cm^-2 interval [28.5,30.0) h. |
| S12, floating-current profiles | `F/work/F4/data/{si_trace_index.csv,floating_raw_traces.npz,floating_voltage_reference.csv,supplement_cell_selection.csv,supplement_traces.npz}`. | Current style source S12; old working S18; `F/work/F4/si/vector/update_supplement.py`, `F/scripts/f4_si.py`. | Git `V/data/experimental/{traces/floating_voltage_reference.csv,representative_cells.csv,protocol.csv,hf_manifest.csv}`; private HF (see `hf_manifest.csv`) `experimental/traces/floating.csv.gz`. Keep the voltage-stage and selected-cell provenance. |
| S13, full-cell cycling | `F/work/F4/data/{cycling.csv,si_cycle_display.csv,supplement_curve_points.csv,supplement_cell_selection.csv}`. | Current style source S13; old working S20; `F/scripts/f4_si.py`, `F/work/F4/si/vector/update_supplement.py`. | Released `V/data/experimental/{traces/cycling.csv,representative_cells.csv,endpoints.csv,si_cycle_display.csv}`. Preserve the display-tail omission separately from endpoint calculation. |
| S14, individual explanation ratings | `F/source/data/ratings/{summary.csv,scores.csv,human.csv,combined.csv}`. | Current style source S14; historical `F/_archive/20261023_layout/scripts/radar.py` reads the summary but is not an exact current layout guarantee. | Existing second-round review outputs and released `V/data/source_data/panels/F3_d_ratings.csv`; first-round human identifiers and comment translations use reviewer1-reviewer5. |
| S15, P1-P4 candidate nominations | `F/source/data/tables/{space.csv,prompt_top20.csv}`; authoritative rankings `V/results/second_round/rankings/model_prompt_top20.csv`. | Current style source S15; historical `F/_archive/20261023_layout/scripts/plots.py`. | Existing second-round rankings; exact latest manual layout is a preserved artifact. |
| S16, feedback-guided shortlist structures | `F/source/data/tables/top20.csv`; `F/source/assets/structures/top20_sources.json`. | Current style source S16; related `F/final/si/source/vector/build.py` restores exact SVG structure mappings. | Existing comparison/expert-review outputs; maintain exact IDs and copied SMILES. |
| S17, lifetime and late retention | `F/work/F4/data/{endpoints.csv,cycling.csv,C80.csv}`. | Current style source S17; old working S21; `F/work/F4/si/vector/update_supplement.py`, `F/scripts/f4_si.py`. | Released `V/data/experimental/{endpoints.csv,C80.csv,traces/cycling.csv,protocol.csv}`. Preserve C80 censoring and unavailable R100 values. |
| S18, ranking sensitivity | `F/work/F4/data/{scores.csv,normalized.csv,sensitivity.csv}`. | Current style source S18; old working S22; `F/work/F4/si/vector/update_supplement.py`, `F/scripts/f4_si.py`. | Released `V/data/experimental/{scores.csv,normalized.csv,sensitivity.csv}` and source-data F4f tables. Endpoint omission retains main normalization; fixed/best-concentration comparisons recalculate it. |
| S19, committee categorical accuracy | `O/A/{A2_categorical.csv,A2_cells.csv}`; cross-check `O/C3/F6_evidence_pairs.csv`. | `F/work/SI/groups/E/parts/E1.pdf`; generator `parts/scripts/build.py E1`; source record `parts/sources.csv`; current package S19. | Released `V/results/committee/blind/{A2_cells.csv,A2_categorical.csv,A2_descriptor_baselines.csv,A2_scores.json}` with provenance. |
| S20, blind and measured endpoint ordering | `O/A/{A2_cells.csv,A2_ordinal.csv}`; `O/C3/{F6_heatmap.csv,F6_evidence_pairs.csv}`. | `F/work/SI/groups/E/parts/E2.pdf`; generator `parts/scripts/build.py E2`; current package S20. | Released `V/results/committee/blind/A2_ordinal.csv` and `V/results/third_round/{F6_heatmap.csv,F6_evidence_pairs.csv}`. Ties use average ranks; benefit directions differ across endpoints. |
| S21, free/complex orbital energies | `D/orbitals.csv`; neutral native images `D/native/`; complex images and provenance `F/work/SI/groups/D/complex_orbitals/`. | `F/work/SI/groups/D/S24.pdf`; `F/work/SI/groups/D/build.py`, function `s24`; current package S21. | Released `V/data/validation/dft_summary_tested.csv` and `dft/orbitals.csv`; optimized XYZ and orbital images remain historical/local or future large-data candidates. Existing wavefunction visualization is not a new SCF calculation. |
| S22, neutral orbital isosurfaces | `D/orbitals.csv`, `grid_sources.csv`, preserved `D/native/*__neutral__MO_Homo.png` and `*MO_Lumo.png`. | `F/work/SI/groups/D/S25.pdf`; `F/work/SI/groups/D/build.py --only-cloud-plate`; historical `D/assemble_native.py`/`native_render.py`. This standalone plate is omitted from the inspected 33-figure package. | Released `V/data/validation/dft_summary_tested.csv` and `dft/orbitals.csv`; native orbital images and exact plate layout remain local-only. Preserve phase/isovalue conventions; do not treat images as numerical wavefunctions. |
| S23, Li coordination and association | `D/{cp_binding.csv,coordinate_index.csv}` and preserved native geometry images. | `F/work/SI/groups/D/S26.pdf`; `groups/D/build.py`, function `s26`; current package S22. | Released `V/data/validation/{dft_summary_tested.csv,dft/cp_binding.csv,dft/coordinate_index.csv}`; optimized XYZ/native images are not included in this Git export. State that CP association includes fragment deformation. |
| S24, first-electron response / defluorination | `D/{first_electron_bonds.csv,net_defluorination.csv}`; preserved geometry/spin images. | `F/work/SI/groups/D/S27.pdf`; `groups/D/build.py`, function `s27`; current package S23. | Released `V/data/validation/{dft_summary_tested.csv,dft/first_electron_bonds.csv,dft/net_defluorination.csv}`; native structure/spin images remain local-only. Keep optimized coupled-cleavage endpoints; do not infer kinetics or SEI composition. |
| S25, final-frame solvation snapshots | `MD/{systems.csv,snapshots.csv}`; preserved `MD/vmd/` images and snapshot provenance. | `F/work/SI/groups/D/S28.pdf`; `groups/D/build.py`, function `s28`; current package S24; historical `MD/render_vmd.py`. | Released `V/data/validation/{md_summary.csv,md/systems.csv,md/forcefield_sources.csv,md/ion_parameters.csv}`. Native snapshots and full input topologies are not Git inputs. No full trajectories in Git or HF plan; one snapshot is not a statistical contact estimate. |
| S26, EC/EMC RDF | `MD/rdf_curves.csv`; underlying preserved `MD/rdf/<label>/{rdf,cn}.xvg` and receipts. | `F/work/SI/groups/D/S29.pdf`; `groups/D/build.py`, `rdf_page`; current package S25. | Released `V/data/validation/{md_summary.csv,md/rdf_curves.csv}`; retain source nm and display Angstrom conversion x10, with g(r)/n(r) unchanged. |
| S27, DMC/additive RDF | Same RDF table/receipts; selected donor-site definitions `MD/site_definitions.csv`. | `F/work/SI/groups/D/S30.pdf`; `groups/D/build.py`, `rdf_page`; current package S26. | Released `V/data/validation/md/{rdf_curves.csv,site_definitions.csv}`. Counts represent selected donor atoms, not molecule coordination numbers. |
| S28, PF6 F/P RDF | Same RDF table/receipts; contact definitions in `MD/site_definitions.csv` and method records. | `F/work/SI/groups/D/S31.pdf`; `groups/D/build.py`, `rdf_page`; current package S27. | Released `V/data/validation/md/{rdf_curves.csv,site_definitions.csv}`; keep F/P cutoffs and cumulative-coordinate definitions distinct. |
| S29, enrichment and time blocks | `MD/{enrichment.csv,time_blocks.csv,first_shell.csv,systems.csv}`. | `F/work/SI/groups/D/S32.pdf`; `groups/D/build.py`, function `s32`; current package S28. | Released `V/data/validation/md_summary.csv` and `md/{time_blocks.csv,enrichment.csv,first_shell.csv,systems.csv}`. One trajectory per composition; block checks are descriptive, not independent replicates. |
| S30, computational/experimental associations | `O/C3/{F6_evidence_pairs.csv,F6_heatmap.csv}`; plotted exports `F/work/SI/groups/E/data/plotted_values.csv`, filter `figure=E3`. | `F/work/SI/groups/E/export/E3.pdf`; `groups/E/build.py`, function `e3`; provenance `groups/E/data/source_hashes.json`; current package S29. | Released `V/results/third_round/{F6_evidence_pairs.csv,F6_heatmap.csv}`, `V/data/validation/` and `V/data/experimental/endpoints.csv`. Correlations use nine measured additives and specified benefit directions. |
| S31, untested nomination composition / HOMO | `O/C3/{composition.csv,molecule_checks.csv,rankings.csv,F6_evidence_pairs.csv}`; `F/work/SI/groups/E/parts/data/{E4_composition.csv,E4_ecdf.csv}`. | `F/work/SI/groups/E/parts/E4.pdf`; `parts/scripts/build.py E4`; `parts/sources.csv`; current package S30. | Released `V/results/third_round/{composition/composition.csv,rankings/rankings.csv,molecule_checks.csv}`. Exclude tested identities without replacement; preserve primary versus availability-independent pools. |
| S32, model support for tested additives | `O/C3/{tested_scores.csv,rankings.csv,F6_evidence_pairs.csv}`; current exported values `F/work/F6/si/closeout/S32_source.csv`. | Current support-only `F/work/F6/si/closeout/S32.pdf`; generator `F/work/F6/scripts/closeout_si.py`; source hashes, runtime and visual-check record `F/work/F6/si/closeout/qa.json`; exports in `closeout/manifest.json`. Historical `F/work/SI/groups/E/parts/E5.pdf` has support plus score heatmap and package ID S31. | Released `V/results/third_round/rankings/model_support.csv` and `V/data/validation/paper_source/S32_source.csv`; paired raw scores are separate in `paper_source/score_heatmap_source.csv`. The historical `closeout/score_heatmap.pdf` belongs to Supplementary Data 4. Do not mistake package S32 (library orbitals) for this figure. |
| S33, library orbital energies of tested additives | Library descriptors in `O/C3/F6_evidence_pairs.csv`; plotted values `F/work/SI/groups/E/data/plotted_values.csv`, filter `figure=E6`. | `F/work/SI/groups/E/export/E6.pdf`; `groups/E/build.py`, function `e6`; current package S32. | Released library descriptor provenance in `V/results/third_round/F6_evidence_pairs.csv`, alongside the separate tested validation summary. Library values must not be silently replaced by later validation orbitals. |
| S34, untested consensus / signature structures | `F/work/SI/groups/E/data/{E7_candidates.csv,E7_selection.json}`; exact canonical SMILES and library-orbital thresholds from `O/C3/` and the source record `groups/E/data/source_hashes.json`. | `F/work/SI/groups/E/export/E7.pdf`; `groups/E/build.py`, function `e7`; current package S33. | Released `V/results/third_round/anhydride_signature_candidates.csv`, rankings and prospective validation summaries; native structure artwork remains local-only. Five P5 consensus candidates plus three signature anhydrides; all are untested. |
| S35, prospective DFT redox map | Accepted `R/.local/validation_hpc/v43/explainability/roundtable/work/C3/round3_dft/validation_20261103/{results.csv,results.json}`; tested references `O/C3/F6_evidence_pairs.csv`; exported `F/work/F6/si/closeout/{S35_source.csv,S35_membership_source.csv}`. | Current `F/work/F6/si/closeout/S35.pdf`; generator `F/work/F6/scripts/closeout_si.py`; source hashes, unchanged-input checks and visual-check record `closeout/qa.json`; exports in `closeout/manifest.json`. It reads full precision and preserves dual A/B membership. No S35 row exists in the inspected 33-row package. | Released `V/data/validation/dft_summary_prospective.csv` and `paper_source/{S35_source.csv,S35_membership_source.csv}` with full precision, set membership, cleavage labels, references and source hashes. Rings show reduction cleavage only. Do not recreate a map from rounded manuscript values. |

The source-recovery record is `F/docs/references/source_recovery.md`. Its
numerical recovery conclusions do not establish that an original layout script
exists. Rejected redraws in `F/work/SI/groups/A`, `B`, and `C` are useful
provenance, but are not the accepted S01-S18 layout masters.

## Released Source Data and Supplementary Data boundary

The public numerical Source Data package is under `V/data/source_data/`.
It contains `SourceData_Figure2.xlsx`, `SourceData_Figure3.xlsx`,
`SourceData_Figure4.xlsx` and `SourceData_Figure6.xlsx`: 24 panel worksheets
across four workbooks, backed by `panels/*.csv`, `workbook_spec.json` and
`manifest.json`. Schematic worksheets are labelled as having no measurements.
The workbook specification maps each worksheet section to logical source IDs
and SHA-256 hashes. See [the Source Data report](source_data.md) for the exact
panel inventory, formula definitions, visual checks and reconstruction commands.

F2e is a documented reconstruction boundary. The original full-precision
composite ranking table was not recovered. Its workbook preserves 15 direct
metric inputs and implements the caption's min-max/equal-weight definition
with transparent formulas. That reconstruction must not be described as an
exact recovery of an unavailable historical composite table.

`V/data/experimental/` now includes identities, conditions, endpoints, scores,
normalization, sensitivity, representative-cell selections, an English protocol
and selected traces, with BE and missing/censored outcomes preserved. There are
84 selected electrochemical cells/trace series (28 per assay) and 28
full-cell condition records. The export retains source row/order information;
it does not create independent replicates or rerun endpoint calculations.

`V/data/validation/` includes tested/prospective DFT summaries, accepted
supporting DFT/MD tables, a retrospective method configuration, source bindings
and four frozen closeout plot-data tables. `V/results/committee/` and
`V/results/third_round/` contain the accepted public summaries, selection and
support tables. Frozen prompt bindings retain the actual accepted source rather
than similarly named earlier drafts. See [the curation report](curation.md) and
[its source disposition table](curation_sources.csv) for included, projected and
excluded inputs. Missing P4/P5 scores remain missing; no imputation was added.

The external manuscript's `M/si.tex` refers to four historical archives under
`M/data/SI/`: `Data1.zip` (electrochemical endpoints), `Data2.zip`
(quantum-chemical outputs), `Data3.zip` (MD outputs), and `Data4.zip` (committee
evidence and candidate pools). Their existence was checked in the historical
workspace. This public package does not certify that every member matches the
latest accepted export. Do not claim archive equivalence without a member/hash
comparison. In particular, S32 support and the separate score heatmap have
distinct current source tables.

Large accepted evidence files are deposited in the [private HF dataset](https://huggingface.co/datasets/AI4QC/FLEX-Literature/tree/e611c7e62aa5ab25ff3724d9e8990e59972586c6/paper_evidence/2026-11-04).
`docs/hf_release_manifest.csv` maps 16,010 retained source files to remote
objects and archive members. See `docs/hf_release_plan.md` for immutable revision
and download/hash verification. Contents include frozen prompt batches, accepted
replies and committee records, selected DFT endpoints and MD inputs/analyses.
Full trajectories are excluded. Dataset access is required; no DOI was created.
Original Excel, Origin and internal-PDF electrochemical files remain local-only
and excluded from the public package. F5 and unpublished pouch/SEM/XRD/XPS
material are excluded.

## Commands, environments and reproducibility status

The repository declares Python >=3.11 in `R/pyproject.toml`. The released
numerical closeout analysis uses the Python standard library and can run from
the repository root:

```powershell
python LLM_Virtual_Screening/scripts/rebuild_public_analysis.py --out analysis-output
```

The output directory must be separate from the published input directories.
The script checks public source bindings and reconstructs seven tables: model
support, tested DFT, MD summary, S32 support, S35 coordinates, S35 set membership
and paired scores. It compares the four closeout plot-data tables to their frozen
public references with an absolute numeric tolerance of 1e-12. This rebuild
covers 1,535 support records, nine tested DFT rows, 28 MD systems, nine S32 rows,
22 S35 points, 14 set-membership rows and 45 paired-score rows. Dual A/B
membership is retained; fourteen prospective entries represent thirteen unique
molecules. It does not run Gaussian, GROMACS or any model API and does not render
final manuscript figure layouts.

`V/scripts/build_paper_source_data.mjs` rebuilds the Source Data workbooks using
the bundled Artifact Tool and the published panel CSV/specification package.
Its runtime dependency setup and exact invocation are documented in
[source_data.md](source_data.md). `V/scripts/prepare_paper_source_data.py` is the
historical-source export entry point; it takes explicit repository, canonical
source and figure-source arguments. Repeating that historical extraction
requires local-only sources. Rebuilding the workbooks from the released CSVs
is a separate operation and must not be described as re-extracting raw assays.

Module dependency files remain under `Molecular_Space_Definition`,
`Molecular_Space_Generation`, `Literature_Mining/molecule_extraction` and
`Webapp/backend`. There is no single verified lock covering all historical
research stages and native rendering tools. Historical figure scripts use
NumPy, pandas, Matplotlib, Pillow, PDF libraries and, where applicable, RDKit,
PowerPoint, VESTA or VMD. Their different recorded environments are not one
interchangeable validated runtime. Public method records in
`V/data/validation/dft/{method_summary.csv,actual_method_routes.csv}` and
`V/data/validation/md/{systems.csv,forcefield_sources.csv,ion_parameters.csv}`
preserve actual computational settings. Existing scientific model IDs,
sampling exceptions, candidate batches and method versions remain frozen.

Existing module checks, in the relevant installed environment, include:

```powershell
python -m unittest Molecular_Space_Generation.tests.test_generation_pipeline
python -m unittest discover -s LLM_Virtual_Screening/tests -p "test_*.py"
```

Those broad checks are not paper-figure rebuild commands. Their actual closeout
results and environment limitations are recorded in the closeout audit; this
map does not claim an additional successful run.

The figure tables retain actual historical generator names/arguments for
traceability. They are not instructions to run mutating recovery scripts
against final masters. In particular, `F/work/SI/scripts/package.py` and the
historical `F/final/si/si_map.csv` encode 33 figures. The manuscript contains
35. The missing standalone neutral-orbital plate, shifted later numbering and
new S35 cannot be fixed by copying same-number files. Public S32/S35 numerical
inputs are implemented; the historical packaging index remains a separate gap.

This snapshot covers all six main figures and the previously checked 35 SI
figures; the author-approved 34-figure mapping is a pending follow-up commit. Remaining boundaries are exact manual-layout reproduction, the
33-versus-35 historical packaging mismatch, the reconstructed F2e composite and the F5 placeholder. No validated
single command creates all final main/SI layouts from a clean public checkout.
No new scientific computation, provider campaign or data upload is implied by
this numerical release.

## Experimental file locations

The Git package keeps endpoints, representative-cell identities, cycling and
small reference tables. The three dense Li-Cu, Li-Li and floating-current
archives are excluded from Git and listed in `V/data/experimental/hf_manifest.csv`
with sizes, SHA256 values, actual HF paths and immutable authenticated URLs.
The deposit remains private. After retrieval, use the
verifier with `--trace-directory` to validate the external files. See
[source_data.md](source_data.md). The canonical raw archive and encoded original
filenames are recorded in `V/data/experimental/provenance.json` and
`raw_manifest.csv`; an ignored worktree copy is not the archive authority.
