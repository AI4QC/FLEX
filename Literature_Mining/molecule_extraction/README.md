# Molecule Extraction

RAG-based mining pipeline for fluorinated liquid electrolytes in Li/Na battery literature.

## Role

- Discover liquid-electrolyte DOIs from curated chemistry and materials journal whitelists.
- Download full text and figures through Crossref, OpenAlex, and publisher TDM routes.
- Parse XML/PDF content into unified text, table, and figure records.
- Use text or multimodal chat models to extract fluorinated electrolyte molecules and reported properties.
- Clean extracted names and SMILES strings with OPSIN, PubChem, CIR, and RDKit.
- Produce seed molecules, discarded-molecule logs, DOI statistics, and distribution figures for downstream workflows.

## Layout

```text
Literature_Mining/molecule_extraction/
|-- src/                         # Library code
|   |-- config.py                # API and model configuration
|   |-- publisher_tdm.py         # Publisher download utilities
|   |-- parsers.py               # XML/PDF normalization
|   |-- chunking.py              # Text/table/figure chunking
|   |-- llm_client.py            # OpenAI-compatible model client
|   |-- extractors.py            # Extraction prompts and parsers
|   |-- doi_discovery.py         # OpenAlex DOI discovery
|   `-- pipeline_core.py         # End-to-end pipeline
|-- scripts/                     # CLI entry points
|-- results/
|   |-- doi/
|   |-- doi_stats/
|   |-- journals/
|   `-- clean_data_result/
|-- examples/                    # runnable demonstrations with network calls
|-- requirements.txt
`-- README.md
```

## Credentials and endpoint

For publisher routes that require access, create
`Literature_Mining/molecule_extraction/API.txt` locally with the applicable keys.
Git ignores this file.

```text
elsevier:YOUR_ELSEVIER_KEY
spring nature:YOUR_SPRINGER_NATURE_KEY
wiley:YOUR_WILEY_KEY
```

For model extraction, set `FLEX_LLM_BASE_URL` to the base URL of your
OpenAI-compatible Chat Completions endpoint. Set `FLEX_LLM_MODEL` to the
endpoint's model identifier and `FLEX_LLM_API_KEY` to its credential in your
local environment. Choose a model that accepts image inputs when processing
figures.

Set your own contact address before running any TDM download:

```bash
export FLEX_CONTACT_EMAIL="you@your-institution.edu"
```

Crossref and the publisher TDM endpoints read it from the `User-Agent` so they can
reach whoever is crawling. It has to be *your* address: complaints about traffic
you generate should not arrive in someone else's inbox. Leave it unset and the
requests still work, in the anonymous pool - slower, and rate-limited harder.

## Install

```bash
pip install -r Literature_Mining/molecule_extraction/requirements.txt
pip install curl_cffi
pip install -e .   # registers the module names; imports fail without it
```

## Typical Workflow

Run every command from the repository root.

Discover candidate DOIs:

```bash
python Literature_Mining/molecule_extraction/scripts/doi_discovery.py
```

Analyze DOI distribution:

```bash
python Literature_Mining/molecule_extraction/scripts/analyze_doi_distribution.py
python Literature_Mining/molecule_extraction/results/doi_stats/draw.py
```

Run a small extraction test:

```bash
python Literature_Mining/molecule_extraction/scripts/run_pipeline.py --mode test --cap_size 10
```

Run the full extraction:

```bash
python Literature_Mining/molecule_extraction/scripts/run_pipeline.py --mode full --doi_csv Literature_Mining/molecule_extraction/results/doi/doi_list_seed.csv
```

Validate and synchronize the final cleaned molecule library:

```bash
python Literature_Mining/molecule_extraction/results/clean_data_result/scripts/data_clean.py
```

## Key Outputs

- `results/doi/doi_list_seed.csv`: DOI seed list.
- `results/doi_stats/doi_analysis.png` and `.pdf`: DOI distribution figure.
- `results/clean_data_result/fluorinated_electrolytes_clean.csv`: final cleaned 822-molecule table.
- `results/clean_data_result/fluorinated_electrolytes_clean.jsonl`: final cleaned 822-molecule records.
- `results/clean_data_result/discarded_molecules_log.csv`: rejection log.

## Notes

- TDM downloads should be run from an environment with valid institutional access when publisher content is not fully open.
- Figure extraction uses captions to select figures for multimodal analysis.
- The cleaned molecule set is the primary input to molecular-space definition and downstream screening.
- Raw LLM extraction outputs remain local. The cleaned seed library is included.
