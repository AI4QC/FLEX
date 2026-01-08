## Electrolyte_ML_Project / LLM_RAG_V3

RAG-based mining pipeline for fluorinated liquid electrolytes (Li/Na batteries).  
This folder is a self-contained version of **LLM_RAG_V3**, including its own `API.txt`, and can
be copied to other machines as a standalone module.

Main responsibilities:
- Discover DOIs of liquid electrolyte papers (with emphasis on fluorinated solvents/additives)
  from a curated whitelist of chemistry/materials journals via OpenAlex.
- Download full text via Crossref/OpenAlex + publisher TDM APIs (XML/PDF) across multiple
  publishers, and obtain both full texts and figure images wherever possible.
- Parse text, tables and figures (including images) into a unified document representation.
- Use SiliconFlow (Qwen‑VL) to extract fluorinated electrolyte molecules and reported
  properties from both text and relevant figures (multimodal).
- Produce cleaned molecule/SMILES lists and property tables for downstream RDKit/UNIMOL
  workflows, together with DOI and molecule statistics and plots.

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
      - official TDM/meta APIs where available (Elsevier XML, Wiley);
      - OpenAlex `best_oa_location` / `primary_location` for MDPI/Hindawi OA PDFs;
      - Crossref text‑mining links + `curl_cffi` (Chrome impersonation + browser headers) for
        ACS/AAAS/PNAS/RSC/Springer/other hosts to obtain PDFs;
      - helper methods to retrieve figure images for XML-based sources (Elsevier Object API,
        Springer image URLs).
  - `parsers.py`  
    - Normalize XML/PDF into a common JSON structure (`sections` / `tables` / `figures`), and
      extract figure captions plus image references (`image_ref` / `image_url`) where available.  
  - `chunking.py`  
    - Split parsed documents into text/table/figure-caption chunks for RAG/LLM, attaching
      `image_path` to figure chunks by:
      - reusing downloaded XML images (Elsevier/Springer);
      - rendering selected PDF pages to PNG for Wiley/RSC/ACS/other PDF-based publishers.  
  - `llm_siliconflow.py`  
    - Create a SiliconFlow client, wrap Qwen‑VL text-only and multimodal (text + image) calls,
      and provide robust JSON parsing (`safe_parse_json_array`).  
  - `extractors.py`  
    - Define prompts for fluorinated electrolyte extraction with strict filtering (only
      fluorinated liquid electrolytes; exclude salts/solid/polymer/electrocatalysis). For figure
      chunks, add OCR-style instructions so Qwen‑VL reads labels inside the image. Apply a
      caption-based heuristic to pre-filter figures and only run multimodal analysis when the
      caption suggests molecular structures / HOMO‑LUMO / ESP diagrams, while keeping a
      configurable cap on main text/table chunks per paper to control cost.  
  - `doi_discovery.py`  
    - OpenAlex DOI discovery utilities:
      - `main_openalex()` – OpenAlex-based discovery from the journal whitelist, using a set of
        liquid‑electrolyte‑focused queries and improved prompts, plus a classifier to filter out
        solid/polymer electrolytes and electrocatalysis works.
      - `TDM_TEST_DOIS` – small multi-publisher DOI set for manual TDM smoke tests.  
  - `pipeline_core.py`  
    - Core pipeline `run_pipeline(...)`: download → parse → (optionally fetch XML figure
      images and render PDF pages) → chunk → (text & image) LLM extraction → aggregate.

- `scripts/` (entrypoint scripts)  
  - `doi_discovery.py`  
    - CLI wrapper calling `src.doi_discovery.main_openalex` to perform DOI discovery via OpenAlex
      using the curated journal whitelist和改进后的检索提示词/过滤逻辑。  
  - `fetch_ooir_journals.py` / `build_journal_whitelist.py`  
    - Helper scripts to prepare and refine the OOIR-based journal whitelist.  
  - `analyze_doi_distribution.py`  
    - Analyze DOI distribution in `data/doi/doi_list_seed.csv` by publisher/journal/year and a
      few coarse categories (Li vs Na, carbonate vs ether/FEC)，并与 `results/doi_stats/` 中的绘图脚本配合，生成 DOI 图谱统计。  
  - `run_pipeline.py`  
    - Uniform pipeline entry:
      - `--mode test` – use a small built-in DOI list (`src.pipeline_core.TEST_DOIS`).  
      - `--mode full` – process all DOIs from a given CSV.  
      - `--doi_csv PATH` – DOI CSV path (full mode).  
      - `--max_papers N` – optional cap on number of papers.  
      - `--max_chunks_per_paper N` / `--cap_size N` – cap chunks per paper (applies to
        text/table chunks; relevant figures are always processed when captions look promising).  
  - `data_clean.py`  
    - Entry script that reads raw LLM molecule outputs from `results/llm_rag_outdata/`,
      standardizes/validates molecules via OPSIN + PubChem + CIR + RDKit filters, and writes a
      cleaned, deduplicated fluorinated‑molecule dataset plus statistics into
      `results/clean_data_result/`，并配合绘图脚本对得到的分子进行图谱统计。

- `requirements.txt` – Python dependencies for this subproject.  
- `results/`  
  - Example outputs and analysis artefacts, including:  
    - curated journal whitelist CSVs under `results/journals/` (e.g. filtered OOIR-based lists);
    - DOI lists under `results/doi/` and DOI distribution statistics/plots under
      `results/doi_stats/`（配合绘图脚本使用）；  
    - raw LLM extraction outputs under `results/llm_rag_outdata/` (per-run molecule JSONL
      files);  
    - cleaned molecule datasets and logs under `results/clean_data_result/` (CSV/JSONL of
      deduplicated fluorinated molecules plus discarded-molecule logs and molecule spectrum
      statistics).

---

## Dependencies & Setup

1. **API keys (`API.txt`, local only)**  
   In `LLM_RAG_V3`, create `API.txt`:
   ```text
   elsevier:YOUR_ELSEVIER_KEY
   spring nature:YOUR_SPRINGER_NATURE_KEY
   wiley:YOUR_WILEY_KEY
   siliconflow:YOUR_SILICONFLOW_API_KEY
   ```
   (You may add more keys, e.g. for RSC, as needed. Do not commit real keys to Git.)  

2. **Install dependencies**

   From the project root (`repo/LLM_RAG_V3/LLM_RAG_V3`):
   ```bash
   pip install -r requirements.txt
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

- Build and review `data/journals/journal_whitelist_ooir.csv` /
  `data/journals/journal_whitelist_ooir_filtered.csv` based on:
  - OOIR Chemistry / Materials Science rankings;  
  - removal of obviously unrelated journals (medicine, food, pure polymer, etc.);  
  - manual addition of key battery/electrolyte journals (e.g. Science (AAAS), PNAS, Chem,
    Chemical Reviews, Chemical Science, Joule, Energy & Environmental Science, etc.).  

These CSVs are then used by OpenAlex-based DOI discovery and downstream analysis.

### 2. DOI discovery via OpenAlex

**DOI discovery via OpenAlex**  
```bash
cd repo/LLM_RAG_V3/LLM_RAG_V3
python scripts/doi_discovery.py
```
Output: `data/doi/doi_list_seed.csv`  

Characteristics:
- Restricts to whitelisted journals (by ISSN).  
- Requires `has_abstract=true`, `publication_year >= 2000`.  
- Uses liquid‑electrolyte‑focused keyword queries and improved prompts, plus an internal
  classifier to keep only liquid and ambiguous works while filtering out solid/polymer and
  electrocatalysis papers.  

The resulting CSV can be used directly as the DOI seed list for TDM + LLM extraction.

### 3. DOI distribution analysis (optional)

```bash
cd repo/LLM_RAG_V3/LLM_RAG_V3
python scripts/analyze_doi_distribution.py
```

Use this to get a quick view of:
- DOI counts by publisher, journal and year;
- approximate breakdown of Li vs Na systems and carbonate vs ether/FEC systems;
- DOI spectrum plots saved under `results/doi_stats/`.

### 4. Run the LLM extraction pipeline

**Small test run**
```bash
cd repo/LLM_RAG_V3/LLM_RAG_V3
python scripts/run_pipeline.py --mode test --cap_size 10
```

- Uses `src.pipeline_core.TEST_DOIS` as a small built-in test set.  
- Performs download → parse → chunk → LLM extraction (including image analysis for caption‑
  prefiltered figures) on a few papers, writing results to `data/llm/` and
  `results/llm_rag_outdata/` (molecules + properties).  

**Full run**
```bash
cd repo/LLM_RAG_V3/LLM_RAG_V3
python scripts/run_pipeline.py --mode full --doi_csv data/doi/doi_list_seed.csv
```

- Iterates over the DOIs in `data/doi/doi_list_seed.csv`.  
- For each DOI, `PublisherTDMDownloader` downloads XML/PDF; parsers convert to JSON; chunks are
  fed into Qwen‑VL to extract fluorinated electrolyte molecules and properties.  
- A caption-based heuristic is used to pre-filter figures; only likely molecular-structure /
  HOMO‑LUMO / ESP figures are sent to the multimodal model, while text/table chunks are limited
  by `max_chunks_per_paper` for cost control.  
- Aggregated results are written to full JSONL files under `data/llm/` (molecule + SMILES list,
  property list) and raw per-run outputs to `results/llm_rag_outdata/`.

### 5. Data cleaning and molecule statistics

- After a run completes, use:
  ```bash
  cd repo/LLM_RAG_V3/LLM_RAG_V3
  python scripts/data_clean.py
  ```
  to read raw molecule JSONL files from `results/llm_rag_outdata/`, resolve names to SMILES via
  OPSIN + PubChem + CIR, standardize structures with RDKit, filter to valid fluorinated liquid
  molecules, and write:
  - a cleaned JSONL/CSV of unique molecules with formula, roles and DOI counts;  
  - a log of discarded molecules and rejection reasons;  
  - molecule-spectrum statistics and plots under `results/clean_data_result/`.  

Downstream RDKit cleaning, feature computation and UNIMOL modeling can then be applied on top of
these cleaned outputs.

