## Project overview

This repository contains my workflow for automatically mining **fluorinated electrolyte literature** using LLM + RAG.
The core steps are:

1. Discover as many relevant DOIs as possible via Crossref keyword search (`doi_discovery.py`).
2. For Elsevier / Springer / Wiley papers, download full text XML/PDF via their TDM APIs (`publisher_tdm.py`).
3. Parse full text into a unified JSON structure and split it into text / table / figure-caption chunks (`parsers.py`, `chunking.py`).
4. Use SiliconFlow’s Qwen-VL (OpenAI-compatible API) to extract molecules and properties from those chunks in a structured way (`llm_siliconflow.py`, `extractors.py`).
5. Aggregate and export a literature-based molecule test set (`pipeline_full.py`), with a small test pipeline for sanity checks (`pipeline_test.py`).

This test set is intended for downstream use with UNIMOL and for structure–property analysis.

---

## Files and modules

- `project.md`  
  - Full design/methodology document (former README), describing project goals, data schema, RAG strategy and LLM setup in detail.

- `config.py`  
  - Loads all API keys from `API.txt`: Elsevier / Springer Nature / Wiley / SiliconFlow.  
  - Defines a unified `USER_AGENT` (includes my email `2019141230195@stu.scu.edu.cn`) and `SILICONFLOW_BASE_URL`.  
  - Main functions:  
    - `load_api_keys(path="API.txt") -> dict`: parse `API.txt` into a `{name: key}` dict.  
    - `get_siliconflow_api_key(keys) -> str`: return the SiliconFlow key or raise if missing.

- `publisher_tdm.py`  
  - Class `PublisherTDMDownloader`: wraps full-text download logic for the three publishers.  
  - Main methods:  
    - `download_elsevier_xml(doi) -> path`: use Elsevier TDM API to download XML.  
    - `download_springer_xml(doi) -> path`: use Springer API to download XML/meta (URL is a typical example; I will adjust to my institution’s TDM documentation).  
    - `download_wiley_pdf(doi) -> path`: use Wiley TDM API to download PDF (also an example that should be checked against the official docs).

- `parsers.py`  
  - `parse_elsevier_xml(xml_path)`: parse Elsevier XML with BeautifulSoup and extract sections/paragraphs/tables/figures.  
  - `parse_springer_xml(xml_path)`: parse Springer XML/PAM and map it into the same unified structure.  
  - `parse_wiley_pdf(pdf_path)`: use PyMuPDF to extract text from PDFs and split into paragraphs.  
  - `save_parsed_document(parsed, out_path)` / `load_parsed_document(path)`: store/load the intermediate JSON representation.

- `chunking.py`  
  - `build_text_chunks(parsed_doc, min_chars=300, max_chars=1500)`:  
    - merge paragraphs in `sections` into text chunks by length;  
    - create separate chunks for tables and figure captions;  
    - each chunk has `chunk_id, doi, source, text, metadata`.

- `llm_siliconflow.py`  
  - `create_siliconflow_client()`:  
    - read the `siliconflow` key from `API.txt`;  
    - construct an OpenAI-compatible client pointing to `https://api.siliconflow.cn/v1`.  
  - `call_qwen_vl_for_text(...)`: text-only Qwen-VL calls.  
  - `call_qwen_vl_for_image(...)`: multimodal call example (image URL format must follow SiliconFlow’s documentation).  
  - `safe_parse_json_array(text)`: robustly parse LLM output into a JSON array (handles ```json``` code blocks, etc.).

- `extractors.py`  
  - Defines the system prompt for fluorinated electrolyte extraction.  
  - `build_text_user_prompt(chunk_text, chunk_metadata)`:  
    - for each chunk, constructs a detailed prompt asking for a strict JSON array of records, where each record includes: molecule name, role (solvent/salt/additive/etc.), fluorination status, F-atom count, F/C and F/O ratios, fluorination sites, HOMO/LUMO/band gap (if present), ESP description, physical properties, `evidence_text`, `llm_confidence`, etc.  
  - `extract_molecules_from_chunks(client, model, chunks, max_chunks)`:  
    - iterates over chunks, calls Qwen-VL, parses JSON output;  
    - attaches `paper_doi`, `chunk_id` and `context_type` for traceability.

- `doi_discovery.py`  
  - Uses Crossref’s public REST API to automatically discover DOIs related to fluorinated electrolytes.  
  - Filters:  
    - type `journal-article` only;  
    - publication year ≥ 2000;  
    - publisher normalized to Elsevier / Wiley / Springer.  
  - Journal priority:  
    - high for typical energy/materials/electrochemistry journals such as Energy Storage Materials, AEM, Joule, Nat. Energy, Nature Communications, EES, Chem, AFM, AM, Angew, JEC, CEJ, etc.;  
    - also high for papers from 2015 onwards; others are medium.  
  - Output:  
    - writes/appends de-duplicated DOIs into `data/doi_list_seed.csv` with columns: `doi,publisher,priority,year,journal,source_query`.

- `pipeline_test.py`  
  - Small-scale test pipeline to check that the whole stack runs end-to-end.  
  - Contains a few example DOIs that I replace with papers I know I can access.  
  - Flow: download → parse → chunk → LLM extraction (up to 10 chunks per paper) → output:  
    - `data/literature_testset_molecules_test.jsonl`.

- `pipeline_full.py`  
  - Full mining pipeline that processes all DOIs in `data/doi_list_seed.csv`.  
  - Flow:  
    1. Read `(doi, publisher, priority)` from the CSV.  
    2. Download full text via `PublisherTDMDownloader`.  
    3. Parse into JSON via `parsers.py` and save into `processed/{publisher}/{doi}.json`.  
    4. Build chunks with `build_text_chunks`.  
    5. Extract molecules and properties with Qwen-VL via `extract_molecules_from_chunks`.  
    6. Aggregate records by `(paper_doi, molecule_name_raw, role)`.  
    7. Write results to `data/literature_testset_molecules_full.jsonl`.

- `requirements.txt`  
  - Dependencies: `requests`, `beautifulsoup4`, `lxml`, `tqdm`, `PyMuPDF`, `openai`.

---

## Setup

1. **API.txt configuration**  
   In my local project root (not committed to GitHub), I create an `API.txt` with keys:
   ```text
   elsevier:YOUR_ELSEVIER_KEY
   spring nature:YOUR_SPRINGER_NATURE_KEY
   wiley:YOUR_WILEY_KEY
   siliconflow:YOUR_SILICONFLOW_API_KEY
   ```
   For the public repo I only keep this template and never commit real keys.

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Set the Qwen-VL model name**  
   In the SiliconFlow console I pick the Qwen-VL model I want (for example `Qwen/Qwen-VL-Chat`, actual name may differ), then set:
   ```bash
   # PowerShell example
   $env:QWEN_VL_MODEL = "Qwen/Qwen-VL-Chat"
   ```

---

## How I use this repo

### 1. Automatically discover fluorinated electrolyte DOIs

I run:
```bash
python doi_discovery.py
```

This script:
- queries Crossref with a set of fluorinated-electrolyte-related keywords;
- keeps journal articles from 2000 onwards, published by Elsevier/Wiley/Springer;
- assigns `priority = high` or `medium` based on journal and year;
- appends new DOIs into `data/doi_list_seed.csv` (no duplicates).

I can run it multiple times; new DOIs are appended.

### 2. Small-scale pipeline test (recommended first)

Once keys and model are set, I run a small test:

```bash
python pipeline_test.py
```

This script:
- uses a small list of DOIs (I edit `TEST_DOIS` to point to specific papers);
- runs download → parse → chunk → LLM extraction (up to 10 chunks per paper);
- writes results to `data/literature_testset_molecules_test.jsonl`.

If the output JSON looks reasonable and clearly reflects FEC/fluorinated solvents mentioned in the paper, I consider the pipeline healthy.

### 3. Full-scale mining of fluorinated electrolyte literature

After `data/doi_list_seed.csv` contains enough DOIs (from `doi_discovery.py` plus any manual additions), I run:

```bash
python pipeline_full.py
```

The script:
- iterates over all DOIs in the CSV;
- downloads XML/PDF full text from the three publishers;
- parses them into unified JSON stored under `processed/...`;
- builds chunks and calls Qwen-VL to extract fluorinated electrolyte molecules and properties (up to 50 chunks per paper);
- aggregates records and writes the final dataset to `data/literature_testset_molecules_full.jsonl`.

I then convert this JSONL into Parquet/CSV, enrich structures via RDKit (SMILES/InChI, F/C, F/O), and feed the molecules plus literature properties into UNIMOL.

---

## Notes

- **Compliance and access**  
  - All TDM requests must be sent from an IP with valid institutional subscriptions (or via VPN).  
  - The `USER_AGENT` already includes my email; for others, this should be adapted to their own institutional address.

- **Crossref coverage**  
  - `doi_discovery.py` already includes keywords for common fluorinated solvents/additives (FEC, HFE, BTFE, TTE, TFFE, LiFSI, LiTFSI, etc.), but I keep extending `KEYWORD_QUERIES` as my focus evolves.  
  - I also update `HIGH_PRIORITY_JOURNALS` when I want to bias towards new or different journals.

- **TDM APIs**  
  - The URL/headers in `publisher_tdm.py` are based on typical public documentation; in practice I align them with my institution’s TDM agreements and the latest official API specs.

- **Cost and rate limiting**  
  - Crossref calls respect `REQUEST_INTERVAL` and per-query size limits.  
  - For LLM extraction I control `max_chunks` per paper based on my budget and desired coverage.

