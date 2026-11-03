# Public data and code curation

This report covers the authorized public committee, P5, third-round and validation
package in the paper-closeout worktree. Canonical scientific and manuscript figure
sources were read only. No model call, new scientific calculation, staging, commit,
push or raw-file move occurred in this work package. The full 81-entry audit plan
was evaluated as a plan, not a copy list. Rows 32-37 and 67 have been integrated with the completed experimental/Source Data
package. Its source-refresh and saved-file verifier are documented in source_data.md.

## Source disposition

[The machine-readable source table](curation_sources.csv) gives all 81 numbered
entries, original source SHA256, selected destinations and reasons. Published
source/destination bindings are in
[the curation manifest](../LLM_Virtual_Screening/data/validation/curation_manifest.json).
The symbols canonical/, figure_workspace/ and computation_archive/ are source
locator labels; absolute private paths are not runtime dependencies.

| Audit row | Source basename | Disposition | Reason / destination |
|---|---|---|---|
| 1 | rankings.csv | published | byte-identical accepted table |
| 2 | composition.csv | published | byte-identical accepted table |
| 3 | availability_p5_new.csv | published | byte-identical accepted table |
| 4 | tested_scores.csv | published | byte-identical accepted table |
| 5 | molecule_checks.csv | published | byte-identical accepted table |
| 6 | endpoint_directions.csv | published | byte-identical accepted table |
| 7 | rationale_evidence.jsonl | projected | Raw response text and regex excerpts excluded; reference flags and counts retained. |
| 8 | F6_evidence_pairs.csv | published | byte-identical accepted table |
| 9 | F6_heatmap.csv | published | byte-identical accepted table |
| 10 | anhydride_signature_candidates.csv | published | byte-identical accepted table |
| 11 | A2_categorical.csv | published | byte-identical accepted table |
| 12 | A2_ordinal.csv | published | byte-identical accepted table |
| 13 | A2_cells.csv | published | byte-identical accepted table |
| 14 | A2_descriptor_baselines.csv | published | byte-identical accepted table |
| 15 | A2_scores.json | published | byte-identical structured accepted data |
| 16 | B_results.json | projected | Initial and discussion response bodies excluded. |
| 17 | B2_audit.json | projected | Complete operational audit excluded; counts and operative rule review retained. |
| 18 | feedback_records.json | published | byte-identical structured accepted data |
| 19 | lessons_mapping.csv | published | byte-identical accepted table |
| 20 | editorial_results.json | excluded | Pre-freeze editorial response record; frozen P5 prompt and lessons_mapping preserve accepted outcome. |
| 21 | P5_editorial_draft.json | deduplicated | Single canonical frozen prompt object; no duplicate under evidence. |
| 22 | P5.schema.json | published | byte-identical structured accepted data |
| 23 | A_independent.md | replaced-source | Audited root config differs; actual official_v2 template matches accepted request and freeze.json, freeze_evidence_cleanup.json, freeze_supplement_20261025.json. |
| 24 | A_discussion.md | replaced-source | Audited root config differs; actual official_v2 template matches accepted request and freeze.json, freeze_evidence_cleanup.json, freeze_supplement_20261025.json. |
| 25 | A_moderator.md | replaced-source | Audited root config differs; actual official_v2 template matches accepted request and freeze.json, freeze_evidence_cleanup.json, freeze_supplement_20261025.json. |
| 26 | B_evidence.md | replaced-source | Audited root config differs; actual official_v2 template matches accepted request and freeze_evidence_cleanup.json, freeze_supplement_20261025.json. |
| 27 | B_discussion.md | replaced-source | Audited root config differs; actual official_v2 template matches accepted request and freeze.json, freeze_evidence_cleanup.json, freeze_supplement_20261025.json. |
| 28 | B_moderator.md | replaced-source | Audited root config differs; actual official_v2 template matches accepted request and freeze.json, freeze_evidence_cleanup.json, freeze_supplement_20261025.json. |
| 29 | C_moderator.md | excluded | C-stage candidate template is not a dependency of actual accepted C1 editorial requests. |
| 30 | C_scoring.md | excluded | C-stage candidate template is not a dependency of actual accepted C1 editorial requests. |
| 31 | P5_editorial_draft.json | published | Actual format is JSON object, so .json corrects the proposed .jsonl suffix; paper P5 = internal P6. |
| 32 | identity_mapping.csv | replaced-source | Current paper-selected identity table is exported from the accepted figure sources; the broader original mapping is not copied. |
| 33 | performance_long.csv | replaced-source | Accepted paper conditions/endpoints are exported with BE and missingness; broader round2 records are not substituted for the displayed endpoints. |
| 34 | cycling_points_long.csv | replaced-source | Only the accepted paper-selected full-cell curves and selected cells are exported; no whole raw workbook duplication. |
| 35 | extract.py | replaced-code | Read-only source refresh uses accepted figure tables and selected NPZ arrays; the original all-workbook extractor is not promoted. |
| 36 | update_identity.py | excluded | Identity patches are preserved in the current accepted identity/provenance table, not replayed automatically. |
| 37 | ce_time_draft.py | excluded | Draft CE analysis is excluded; accepted endpoint values and selected traces remain the authority. |
| 38 | results.csv | published | source locators normalized; scientific cells unchanged |
| 39 | assemble_results.py | excluded | Requires original hash-bound snapshots, native runtime topology parser and non-public Gaussian source reports; accepted ABC CSV is the public assembly input. |
| 40 | review_initial.py | excluded | Contains SSH snapshot collection with a private host/config and native postprocess imports; no remote review wrapper published. |
| 41 | review_followup.py | excluded | Contains SSH follow-up collection and native CP/Li endpoint review; non-public snapshot/runtime dependencies excluded. |
| 42 | review_d2.py | excluded | Contains SSH D2 collection and native radical-endpoint checks; non-public snapshot/runtime dependencies excluded. |
| 43 | review_d6_new.py | excluded | Calls the SSH collector/native D6 runtime through review_d2; not an offline public endpoint builder. |
| 44 | dft_core_summary.csv | excluded | Earlier integration/draft status; accepted manuscript tables and source SHA256 retained instead. |
| 45 | free_integrated.json | excluded | Earlier integration/draft status; accepted manuscript tables and source SHA256 retained instead. |
| 46 | CP_integrated.json | excluded | Earlier integration/draft status; accepted manuscript tables and source SHA256 retained instead. |
| 47 | D2_integrated.json | excluded | Earlier integration/draft status; accepted manuscript tables and source SHA256 retained instead. |
| 48 | D6_integrated.json | excluded | Earlier integration/draft status; accepted manuscript tables and source SHA256 retained instead. |
| 49 | net_defluorination.json | excluded | Earlier integration/draft status; accepted manuscript tables and source SHA256 retained instead. |
| 50 | validation_protocol.json | projected | Retrospective scientific subset with actual-route/system table references; no active runtime flags. |
| 51 | method_summary.csv | published | byte-identical accepted table |
| 52 | actual_method_routes.csv | published | source locators normalized; scientific cells unchanged |
| 53 | orbitals.csv | published | byte-identical accepted table |
| 54 | cp_binding.csv | published | source locators normalized; scientific cells unchanged |
| 55 | coordinate_index.csv | published | source locators normalized; scientific cells unchanged |
| 56 | first_electron_bonds.csv | published | source locators normalized; scientific cells unchanged |
| 57 | net_defluorination.csv | published | source locators normalized; scientific cells unchanged |
| 58 | systems.csv | published | source locators normalized; scientific cells unchanged |
| 59 | forcefield_sources.csv | published | byte-identical accepted table |
| 60 | ion_parameters.csv | published | byte-identical accepted table |
| 61 | rdf_curves.csv | published | byte-identical accepted table |
| 62 | site_definitions.csv | published | source locators normalized; scientific cells unchanged |
| 63 | enrichment.csv | published | source locators normalized; scientific cells unchanged |
| 64 | time_blocks.csv | published | source locators normalized; scientific cells unchanged |
| 65 | first_shell.csv | published | source locators normalized; scientific cells unchanged |
| 66 | f3_cycle.py | excluded | Captures recovery archives and patches Figure3.pptx; depends on original cycling workspace and saved PowerPoint state. |
| 67 | experimental_summary.py | covered | Accepted concentration-median summaries are preserved; the saved-file verifier independently checks selected endpoints. The external figure wrapper is not a public entry point. |
| 68 | f4_ce.py | excluded | Rewrites CE-normalized tables against an archived checkpoint and imports f4_polarization; revision script is not a clean final analysis entry point. |
| 69 | f4_polarization.py | excluded | Imports private polarization source and archived score/PPT checkpoint; includes reanalysis and PPT patching, not a standalone final builder. |
| 70 | f4_supplement.py | excluded | Imports roundtable supplementary data into archived F4 tables and rewrites NPZ/selection files; one-time revision workflow excluded. |
| 71 | f4_si.py | excluded | Depends on unpublished editable_plot layer exporter, palettes and original NPZ indices; numerical experimental inputs handled by the experimental package. |
| 72 | retention.py | excluded | Explicitly patches saved PowerPoint from a recovery checkpoint and checks office lock state; not a reproducible fresh figure build. |
| 73 | update_supplement.py | excluded | Verifies/redraws against existing SVG/PDF baselines and imports F4 figure code; depends on original workspace and baseline artifacts. |
| 74 | build.py | excluded | Style-only assembly mixes accepted tables with native orbital/bond PNGs, palettes and preserved source/check baselines; numeric tables published separately. |
| 75 | build.py | excluded | External figure composition uses local palettes/runtime, RDKit/reportlab fonts and original full candidate cards; public numeric committee inputs retained. |
| 76 | build.py | excluded | Display-only redraw contains hardcoded figure/committee roots, external runtime and palette sources; numerical input coverage retained in public tables. |
| 77 | closeout_si.py | excluded | Extracted accepted S32/S35/score plot-input assembly into rebuild_public_analysis.py; original also depends on private PDF runtime, palettes and final figure assembly. |
| 78 | S32_source.csv | published | byte-identical accepted table |
| 79 | S35_source.csv | published | byte-identical accepted table |
| 80 | S35_membership_source.csv | published | byte-identical accepted table |
| 81 | score_heatmap_source.csv | published | byte-identical accepted table |

## Material source corrections

The six proposed root-config A/B templates differ from the actual accepted
A2/B2 templates. Actual official_v2 templates match valid accepted request prefixes;
B_evidence matches subsequent evidence-cleanup/supplement freeze hashes. Initial
freeze hashes are not substituted for the later B2 request. C_moderator/C_scoring
were not used by the actual C1 editorial requests and are excluded. Actual C1
prompt strings are separately published with request/receipt bindings.

The frozen P5 source is a JSON object. Its single public destination uses .json,
with paper P5 = internal li_metal_additive_v009_p6 explicitly documented. Exact
bytes match both C2 campaign inputs and the format revision. Earlier core
integration files with draft/review_pending states remain excluded. Scientific
source statuses retained in accepted handoff tables are never relabelled accepted.

Native prospective assembly and review scripts depend on non-public snapshots,
raw calculations and runtime environments. Local figure scripts depend on the
external figure workspace, PowerPoint recovery state or unpublished inputs.
They are excluded rather than promoted behind superficial portability flags.
The public standard-library assembly script reproduces numerical summaries and
accepted closeout plot inputs from published tables. It does not rerun the
underlying Gaussian/GROMACS calculations or reproduce manually assembled layouts.

## Verification

The offline rebuild verified 51 source-to-public input bindings and reconstructed
1,535 model/list/candidate support records, nine tested-additive DFT rows and
28 MD systems. All four frozen closeout source tables matched field by field:
nine S32 rows, 22 unique S35 plotted identities, 14 ABC set memberships and
45 molecule/member score pairs. Numeric comparisons allow only 1e-12 absolute
CSV serialization differences; missing cells remain missing. The observed display
window counts remain A: two of five, B: three of six, C: three of three.

All 1,060 accepted P5 model/batch receipts matched frozen prompt/schema/batch
metadata; every accepted selection SHA256 matched actual selection bytes.
All 212 original candidate batch SHA256 values matched their source bytes.
All accepted configuration hashes match the current frozen configuration.
Returned observable model IDs are GPT openai/gpt-5.5, qwen3.7-max,
gemini-3.1-pro-preview, claude-opus-4-8 and minimax-m3. These do not establish
unexposed backend builds. Provider credentials, endpoints, costs and raw model
response bodies are excluded from public metadata.

Copied/projected CSVs were compared to originals: only source locator columns
changed. All other candidate identities, SMILES, numeric values and missing cells
remained exactly equal. Public intended text contains no CJK characters or
private absolute user/cluster paths. Scoped negative checks verified rejection
of a changed input hash and an inconsistent frozen plot value. This report does
not claim raw calculation reproduction, a complete original-response release,
scientific validation of retrospective rules, or whole-figure layout equivalence.

The branch-local complete `LLM_Virtual_Screening/tests` unittest discovery ran
once with the existing review environment: **97 tests passed in 9.540 seconds**.
Its model-runner messages exercise mocked transport; no provider campaign or D5
calculation was launched. Log: ignored `.local/repo_closeout/public_full_unittest.log`.
This clean branch suite differs from the canonical checkout's 459-test audit,
which also discovered unpublished local test files; those files were not copied.
The final public manifest shape was also checked using the repository generic
manifest pair resolver: 51 curated public bindings and all four package manifests
resolved to existing public files with matching SHA256. Source hashes were not
replaced by destination hashes.
