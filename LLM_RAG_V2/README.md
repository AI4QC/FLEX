## Electrolyte_ML_Project / LLM_RAG_V2

RAG-based mining pipeline for fluorinated liquid electrolytes (Li/Na batteries).  
This folder is a self-contained version of **LLM_RAG_V2** intended to be easily copied to
other machines (including its own `API.txt`).

Main responsibilities:
- Discover DOIs of liquid electrolyte papers (with emphasis on fluorinated solvents/additives)
  from top chemistry/materials journals.
- Download full text via Crossref/OpenAlex + publisher TDM APIs (XML/PDF).
- Use SiliconFlow (Qwen‑VL) to extract fluorinated electrolyte molecules and reported properties.
- Produce molecule/SMILES lists and property tables for downstream RDKit/UNIMOL workflows.

---

## Layout

- `project.md`  
  - High-level design: goals, data schema, overall pipeline.

- `src/` (library code)  
  - `config.py`  
    - Reads `API.txt` (kept in this folder) and defines a unified `USER_AGENT` and SiliconFlow
      configuration.
  - `publisher_tdm.py`  
    - `PublisherTDMDownloader`: TDM downloader for Elsevier, Springer, Wiley, RSC, ACS, AAAS,
      PNAS, MDPI, Hindawi and others. Uses:
      - official TDM/meta APIs where available (Elsevier/Springer/Wiley);
      - OpenAlex `best_oa_location` / `primary_location` for MDPI/Hindawi OA PDFs;
      - Crossref text‑mining links + `curl_cffi` (Chrome impersonation + browser headers) for
        ACS/AAAS/PNAS/RSC/other hosts.
  - `parsers.py`  
    - Normalize XML/PDF into a common JSON structure (`sections` / `tables` / `figures`).  
  - `chunking.py`  
    - Split parsed documents into text chunks for RAG/LLM.  
  - `llm_siliconflow.py`  
    - Create a SiliconFlow client, wrap Qwen‑VL calls and JSON parsing.  
  - `extractors.py`  
    - Define prompts for fluorinated electrolyte extraction and run batched LLM calls over chunks.  
  - `doi_discovery.py`  
    - Crossref/OpenAlex DOI discovery utilities:
      - `main_openalex()` – OpenAlex-based discovery from the journal whitelist.  
      - `main_crossref()` – Crossref-based discovery from the same whitelist.  
      - `TDM_TEST_DOIS` – small multi-publisher DOI set for manual TDM smoke tests.  
  - `pipeline_core.py`  
    - Core pipeline `run_pipeline(...)`: download → parse → chunk → extract → aggregate.

- `scripts/` (entrypoint scripts)  
  - `doi_discovery_openalex.py`  
    - CLI wrapper calling `src.doi_discovery.main_openalex`.  
  - `doi_discovery_crossref.py`  
    - CLI wrapper calling `src.doi_discovery.main_crossref`.  
  - `fetch_ooir_journals.py` / `build_journal_whitelist.py`  
    - Helper scripts to prepare and refine the OOIR-based journal whitelist.  
  - `analyze_doi_distribution.py`  
    - Analyze DOI distribution in `data/doi_list_seed_v1_4.csv` by publisher/journal/year and a
      few coarse categories (Li vs Na, carbonate vs ether/FEC).  
  - `run_pipeline.py`  
    - Uniform pipeline entry:
      - `--mode test` – use a small built-in DOI list (`src.pipeline_core.TEST_DOIS`).  
      - `--mode full` – process all DOIs from a given CSV.  
      - `--doi_csv PATH` – DOI CSV path (full mode).  
      - `--max_papers N` – optional cap on number of papers.  
      - `--max_chunks_per_paper N` / `--cap_size N` – cap chunks per paper.  

- `requirements.txt` – Python dependencies for this subproject.

> Note: raw full-text files (publisher PDFs/XML) may be copyright-protected. The public
> repository only exposes derived/processed JSONL and analysis outputs; `raw/` is not meant to
> be published as-is.

---

## Dependencies & Setup

1. **API keys (`API.txt`, local only)**  
   In `LLM_RAG_V2`, create `API.txt`:
   ```text
   elsevier:YOUR_ELSEVIER_KEY
   spring nature:YOUR_SPRINGER_NATURE_KEY
   wiley:YOUR_WILEY_KEY
   siliconflow:YOUR_SILICONFLOW_API_KEY
   ```
   (You may add more keys, e.g. for RSC, as needed. Do not commit real keys to Git.)  

2. **Install dependencies**

   From the repository root:
   ```bash
   pip install -r LLM_RAG_V2/requirements.txt
   pip install curl_cffi
   ```

3. **Configure Qwen‑VL (SiliconFlow)**

   Choose a Qwen‑VL model on SiliconFlow (e.g. `Qwen/Qwen-VL-Chat`) and set:
   ```bash
   # PowerShell example
   $env:QWEN_VL_MODEL = "Qwen/Qwen-VL-Chat"
   ```

4. **Network & access**

   - TDM downloads should be run from an environment with valid institutional access (IP/VPN)
     to the relevant publishers.  
   - All HTTP calls use `src.config.USER_AGENT`, which includes a contact email and should be
     kept up to date.

---

## Recommended Workflow

### 1. Journal whitelist (OOIR + manual curation)

- Build and review `data/journal_whitelist_ooir_v1_4.csv` /
  `data/journal_whitelist_ooir_v1_4_filtered.csv` based on:
  - OOIR Chemistry / Materials Science rankings;  
  - removal of obviously unrelated journals (medicine, food, pure polymer, etc.);  
  - manual addition of key battery/electrolyte journals (e.g. Science (AAAS), PNAS, Chem,
    Chemical Reviews, Chemical Science, Joule, Energy & Environmental Science, etc.).  

These CSVs are then used by both OpenAlex and Crossref DOI discovery.

### 2. DOI discovery via OpenAlex + Crossref

**OpenAlex discovery (search engine stage)**  
```bash
cd LLM_RAG_V2
python scripts/doi_discovery_openalex.py
```
Output: `data/doi_list_seed_openalex_v1_4.csv`  

Characteristics:
- Restricts to whitelisted journals (by ISSN).  
- Requires `has_abstract=true`, `publication_year >= 2000`.  
- Uses broad + fluorinated electrolyte queries.  
- Classifies each work as `liquid`, `solid_or_polymer`, `electrocatalysis` or `unknown`, and
  keeps only `liquid` and `unknown`.  

**Crossref discovery (main DOI list)**  
```bash
python scripts/doi_discovery_crossref.py
```
Output: `data/doi_list_seed_v1_4.csv`  

Characteristics:
- Uses the same journal whitelist.  
- Runs broad liquid electrolyte queries plus fluorinated electrolyte queries.  
- Filters out obvious solid/polymer/inorganic electrolytes based on Crossref title/journal/
  subject fields.  

The Crossref CSV is the primary input for downstream TDM + LLM extraction.

### 3. DOI distribution analysis (optional)

```bash
python scripts/analyze_doi_distribution.py
```

Use this to get a quick view of:
- DOI counts by publisher, journal and year;
- approximate breakdown of Li vs Na systems and carbonate vs ether/FEC systems.

### 4. Run the LLM extraction pipeline

**Small test run**
```bash
python scripts/run_pipeline.py --mode test --cap_size 10
```

- Uses `src.pipeline_core.TEST_DOIS` as a small built-in test set.  
- Performs download → parse → chunk → LLM extraction on a few papers, writing results to
  `data/literature_testset_molecules_test.jsonl` (and corresponding properties files).

**Full run**
```bash
python scripts/run_pipeline.py --mode full --doi_csv data/doi_list_seed_v1_4.csv
```

- Iterates over the DOIs in `doi_list_seed_v1_4.csv`.  
- For each DOI, `PublisherTDMDownloader` downloads XML/PDF; parsers convert to JSON; chunks are
  fed into Qwen‑VL to extract fluorinated electrolyte molecules and properties.  
- Aggregated results are written to full JSONL files under `data/` (molecule + SMILES list,
  property list), ready for RDKit/UNIMOL and further analysis.

Downstream RDKit cleaning, feature computation and UNIMOL modeling can then be applied on top of
these JSONL/Parquet/CSV outputs.
