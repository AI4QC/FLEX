# Literature RAG Records

Consolidated structured RAG dataset for the fluorinated-electrolyte literature
workflow.

| File | Contents |
|---|---|
| `molecules.jsonl` | 7,113 extracted molecule records |
| `properties.jsonl` | 7,113 extracted property records |
| `evidence.csv` | 4,223 cleaned molecule-evidence rows |
| `molecule_library.csv` / `.jsonl` | Final 822-molecule library |
| `molecule_id_mapping.csv` | Stable library, dataset, and computation IDs |
| `doi_inventory.csv` | 7,537 unique literature DOI records |
| `coverage_summary.json` | Corpus coverage summary |
| `fulltext_failures.csv` | 114 unavailable full-text records |
| `manifest.json` | Row counts, file sizes, and SHA-256 hashes |

The existing Insight dataset contains document-level design summaries used by
the Webapp knowledge view. This RAG dataset contains the underlying structured
molecule, property, evidence, and DOI records.

Publisher full text and the processed full-text corpus are not included. The
repository publishes the structured records required for database and graph use
without redistributing article content.
