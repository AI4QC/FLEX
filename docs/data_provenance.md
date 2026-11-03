# Data Provenance

## Maintained sources

| Workflow stage | Maintained input/output |
|---|---|
| Literature mining | Clean seed library, structured RAG records, and Insight summaries under `Literature_Mining/` |
| Space definition | Curated analysis tables, projections, clusters, and reports under `Molecular_Space_Definition/outputs/` |
| Space generation | Final staged selected molecules and manifests under `Molecular_Space_Generation/outputs/staged_generation_20k_current822/` |
| Virtual screening | Prompt/config/schema source, processed DFT labels, and consolidated results under `LLM_Virtual_Screening/` |

The final molecular space contains 822 literature-derived seed rows and 23,505
generated PubChem-validated rows. The formal screening set uses the 21,131
generated rows with complete SP/ESP labels and excludes seed rows from model
cards.

## External computation inputs

AutoDFT and AutoMD implementations are maintained outside this repository.
Their exported tables are optional inputs to candidate-pool construction and
must be identified by path, version, and SHA256 in run manifests. Historical
manifests retain original computation paths as provenance rather than current
repository dependencies.

The repository publishes one processed 24,327-row DFT export for the Webapp.
Rows with all published descriptors are `complete`; calculations awaiting a
usable result are `pending` with null descriptor fields. Source-export hashes
preserve provenance without making AutoDFT a repository dependency.

`Literature_Mining/rag_records/` is the structured molecule, property, evidence,
and DOI handoff. Publisher PDF/XML full text is excluded. The separate Insight
JSONL is a document-level graph/search projection and remains independently
traceable.

Large feature matrices, local model assets, raw provider responses, credentials,
and retry workspaces remain outside ordinary Git. Publication results must carry
source hashes sufficient to map them back to their frozen inputs.

## Paper closeout exports

The curated packages under `LLM_Virtual_Screening/results/committee`,
`results/third_round`, `data/experimental`, and `data/validation` preserve the
accepted numerical results and explicit missingness. The ABC DFT table has
14 group entries for 13 distinct molecules; VS_C01909 belongs to A and B.
Coupled-cleavage endpoints retain their reported potentials and bond labels.
Human review identifiers are reviewer1 through reviewer5; the identity key is
local only. Raw proprietary experimental files remain in the canonical local archive
declared in `data/experimental/provenance.json` and `raw_manifest.csv`. The
ignored worktree `raw/` copies are not authoritative. Three dense selected
trace archives are uploaded private HF assets; Git keeps their SHA256 inventory in
`data/experimental/hf_manifest.csv` alongside the endpoint and cycling tables.
See `docs/curation_sources.csv` and package manifests for source bindings.
The accepted-only HF inventory is `docs/hf_release_manifest.csv`.
See `docs/hf_release_plan.md` for the private dataset URL, immutable revision,
archive hashes and download verification. No DOI was created.
