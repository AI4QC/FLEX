# Data, code and Source Data: submission draft

Status: draft for author and Claude review, updated 4 November 2026. The review branch contains curated packages. Supporting files have been deposited in the private HF dataset at the immutable revision below. Dataset access is required; public availability must not be claimed while access remains restricted. No DOI has been created. The target is Nature Energy.

## Requirements checked

Nature Energy follows Nature Portfolio reporting and sharing policies. Its editorial-policy page calls for software-submission information when new code is central to the claims. Its AIP guidance encourages figure source data and specifies Excel files, one per relevant figure, for statistics source data; the figure must be identified inside the file. A worksheet per panel is our proposed organisation, not an additional journal rule. Complex supplementary data may be supplied as Excel or CSV. These are final-production instructions; the editor may request additional materials during review. Sources: [Editorial policies](https://www.nature.com/nenergy/editorial-policies), [AIP and formatting, sections 10-11](https://www.nature.com/nenergy/submission-guidelines/aip-and-formatting).

The common reporting policy requires a data-availability statement and access to supporting data, materials and protocols, with justified restrictions described. Central custom code needs its own Code availability statement. Permanent archived code versions and data citations are recommended; a mutable GitHub or HF branch is not an immutable publication release. Source: [Nature Portfolio reporting standards](https://www.nature.com/nature/editorial-policies/reporting-standards). The Nature Energy-specific reporting URL returned a cookie redirect during this check; the common policy was available in the indexed official text. No journal endorsement of HF specifically is inferred.

Keeping proprietary electrochemical project files locally can coexist with public numerical Source Data. The public exports must include the measurements and transformations needed to reproduce the claims, not only rendered curves or SHA-256 fingerprints. A raw-file hash proves identity but does not provide the data. The requested raw-file-on-request sentence is retained below; whether an editor asks for those originals cannot be predetermined. Do not upload unpublished F5 or characterisation data under this plan.

## Proposed Data availability statement

The data supporting the findings of this study are provided in the Supplementary Information, Supplementary Data and Source Data files, and in the FLEX repository (https://github.com/AI4QC/FLEX). The larger supporting datasets, including frozen screening prompt batches and accepted model responses, accepted committee records, DFT structures and compressed calculation logs, and MD inputs and analysis outputs, are deposited in the private Hugging Face dataset [AI4QC/FLEX-Literature](https://huggingface.co/datasets/AI4QC/FLEX-Literature/tree/e611c7e62aa5ab25ff3724d9e8990e59972586c6/paper_evidence/2026-11-04) (access by permission). Numerical electrochemical data underlying the figures are included in the Source Data files. Original electrochemical instrument and project files are available from the corresponding author on reasonable request. Source data are provided with this paper.

## Proposed Code availability statement

The code used for molecular-space construction, candidate screening, analysis and figure preparation is available in the FLEX repository at https://github.com/AI4QC/FLEX under the MIT licence. The version associated with this manuscript is [RELEASE TAG AND COMMIT]. A permanent archive identifier will be added when the publication release is deposited.

The last sentence is a working-draft placeholder; replace it with the actual archive citation/DOI before the publication version, rather than claiming a DOI exists. The MIT licence is present in the current repository; third-party tools and datasets retain their own terms. Verify distribution rights for every new dataset and model output at packaging. The code statement describes the intended completed release, not the current incomplete working tree.

## Source Data organisation

The current author-approved delivery is four main-figure workbooks: F2, F3, F4 and F6, with one worksheet per panel. Supplementary-figure numerical data are supplied through Supplementary Data and the repository; no per-SI-figure workbook set is being created. Conceptual-only figures receive a source/provenance entry in the index, not invented numerical sheets. F5 remains a placeholder and is not a releasable experimental dataset.

Each workbook has:

- `README`: figure identifier, panel inventory, units, data definitions, source paths within the publication bundle, SHA-256 values, script and revision, tested/unmeasured distinction, and exclusions.
- One worksheet per panel (for example `a`, `b`, `c`), with tidy numerical rows and stable molecule/cell/model identifiers. Keep raw plotted values and sample size; never recover values from pixels.
- `analysis`: exact aggregation, normalisation, reference values, missingness, pairing and error definitions needed to obtain the plotted values; provide formulae or script references.

For F3/F4, retain concentration, cell identity, base-electrolyte reference and time/cycle/current units. Export only the representative traces actually used in the paper, while retaining all measurements used in reported endpoint statistics. For F6 and the corresponding SI evidence figures (final numbering pending), retain ranking type, P4/P5 condition, member, candidate ID, tested status, support count, motif flags, orbital energies, redox references and cleavage labels. The ABC redox map (old S35, planned S34) has 22 unique plotted molecules (9 tested + 13 candidates); its group table has 14 candidate rows because VS_C01909 belongs to A and B. Both representations must be explicit.

Put dense traces in accompanying UTF-8 CSV/CSV.GZ files when needed and link them from the relevant worksheet; retain an Excel figure-level index for the journal. Keep workbook/export hashes in `LLM_Virtual_Screening/data/source_data/manifest.json` and external trace paths/hashes in `LLM_Virtual_Screening/data/experimental/hf_manifest.csv`. The three dense CSV.GZ archives are verified private HF files, not Git data; immutable URLs are in the external manifest. Do not put local user names, cluster paths, secret files, raw proprietary workbooks, or reviewer identity mappings into the public workbooks. Reviewer labels must be reviewer1-reviewer5 consistently; the five-expert candidate review remains distinct from the two-expert explanation assessment (Expert1 and Expert2).

See `paper_reproduction.md` for the figure-to-data-to-script map. That file distinguishes present assets from planned publication locations. HF object sizes and the uploaded source inventory are supplied by `hf_release_plan.md` and `hf_release_manifest.csv`. Five authoritative local original files are recorded in the experimental raw manifest; ignored worktree copies are non-authoritative.
