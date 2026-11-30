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

The [RAG records](../Literature_Mining/rag_records/README.md) contain structured
molecule, property, evidence and DOI records. The separate Insight JSONL is a
document-level graph and search projection with its own source bindings.
Publisher PDF/XML full text is excluded.

Large feature matrices, local model assets, raw provider responses, credentials,
and retry workspaces remain outside ordinary Git. Publication results must carry
source hashes sufficient to map them back to their frozen inputs.

## Published analysis exports

The [committee results](../LLM_Virtual_Screening/results/committee/README.md),
[Mechanism-guided screening](../LLM_Virtual_Screening/results/third_round/README.md),
[experimental data](../LLM_Virtual_Screening/data/experimental/README.md) and
[validation tables](../LLM_Virtual_Screening/data/validation/README.md) preserve
the accepted numerical results and mark missing values. The A/B/C DFT table has
14 group entries for 13 distinct molecules. VS_C01909 belongs to A and B.
Coupled-cleavage endpoints retain their reported potentials and bond labels.
Human review identifiers run from `reviewer1` through `reviewer5`.

The authors retain the raw experimental files listed in the
[raw inventory](../LLM_Virtual_Screening/data/experimental/raw_manifest.csv).
The [experimental trace inventory](../LLM_Virtual_Screening/data/experimental/hf_manifest.csv)
records immutable download URLs and SHA-256 hashes for three selected
full-trace exports. The [Hugging Face release inventory](hf_release_manifest.csv)
records the other remote objects and archive members. See the [paper reproduction
map](paper_reproduction.md) for access and figure-to-file references.
