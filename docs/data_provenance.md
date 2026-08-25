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
