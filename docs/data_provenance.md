# Data provenance

## Repository sources

| Workflow stage | Inputs and outputs |
|---|---|
| Literature mining | Clean seed library, structured RAG records and Insight summaries under `Literature_Mining/` |
| Space definition | Analysis tables, projections, clusters and reports under `Molecular_Space_Definition/outputs/` |
| Space generation | Staged selected molecules and manifests under `Molecular_Space_Generation/outputs/staged_generation_20k_current822/` |
| Virtual screening | Prompts, configuration, schemas, processed DFT labels and consolidated results under `LLM_Virtual_Screening/` |

The final molecular space contains 822 literature-derived seed rows and 23,505
generated PubChem-validated rows. The formal screening set contains the 21,131
generated rows with complete SP/ESP labels. Candidate cards use this generated
subset.

`Literature_Mining/rag_records/` contains structured molecule, property,
evidence and DOI records. Insight JSONL provides document-level graph/search
records with source attribution. Publisher PDF/XML full texts are retained
outside Git.

## Computational and paper data

AutoDFT and AutoMD are external computation implementations. Their exported
tables are identified by version and SHA-256 in run manifests. The processed
24,327-row DFT export serves the Webapp: `complete` rows have published
descriptors, and `pending` rows have null descriptor fields.

`LLM_Virtual_Screening/results/committee/`, `results/third_round/`,
`data/experimental/` and `data/validation/` contain paper tables with source
bindings and package manifests. Fourteen prospective DFT set entries represent
thirteen unique molecules; VS_C01909 belongs to A and B. Coupled-cleavage
endpoints retain their potentials and bond labels. Human review identifiers
are `reviewer1` through `reviewer5`.

The four workbooks and panel CSVs in `LLM_Virtual_Screening/data/source_data/`
provide main-figure numerical Source Data. The
[paper reproduction map](paper_reproduction.md) connects figure subjects,
inputs and processing scripts; [source_data.md](source_data.md) defines units
and workbook commands.

## Data distribution

Git contains the curated numerical tables, cycling observations, code, prompts
and SHA-256 manifests. Large accepted evidence is stored in the
[HF dataset](https://huggingface.co/datasets/AI4QC/FLEX-Literature): frozen
prompt batches, accepted model responses and committee records, DFT structures
and compressed logs, and MD inputs and analysis outputs.
[The HF inventory](hf_release_manifest.csv) maps these records to remote objects
and archive members.

Source identifiers use `huggingface:AI4QC/FLEX-Literature:<object>#<member>`
for files inside HF archives and `author_retained:<SHA256>` for files retained
by the authors and available on reasonable request. The hash identifies the
source bytes; package manifests separately identify the distributed file bytes.

The three dense selected electrochemical traces use the download URLs,
revisions, sizes and hashes in
`LLM_Virtual_Screening/data/experimental/hf_manifest.csv`. The dataset is
private and requires access. Original electrochemical workbooks, Origin files
and acquisition PDFs are retained by the authors and available on request.
Their integrity identifiers are in
`LLM_Virtual_Screening/data/experimental/raw_manifest.csv`.
