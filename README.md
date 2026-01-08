# Electrolyte_ML_Project

RAG-based project for mining fluorinated liquid electrolyte molecules from the literature.  
The main code lives under `LLM_RAG_V3/`, which implements a RAG + multimodal LLM pipeline
to extract fluorinated liquid electrolytes and their properties from both text and figures.

---

## Repository layout

```text
Electrolyte_ML_Project/
├─ LLM_RAG_V3/             # Fluorinated electrolyte RAG pipeline (current main project)
│  └─ LLM_RAG_V3/          # Subproject root (src / scripts / results / test)
├─ old_unused/             # Early molecule-generation / Gaussian scripts (reference only)
└─ .gitignore              # Standard Python / IDE ignore configuration
```

> To run the current LLM/RAG pipeline, please refer to  
> `LLM_RAG_V3/LLM_RAG_V3/README.md`. The rest of this file gives only a minimal
> top-level overview.

---

## Dependencies & setup

- Python ≥ 3.9 (Conda environment recommended).  
- Install dependencies (from the repo root):
  ```bash
  pip install -r repo/LLM_RAG_V3/LLM_RAG_V3/requirements.txt
  ```

- Under `repo/LLM_RAG_V3/LLM_RAG_V3`, create a local `API.txt` (**do not commit it**), e.g.:
  ```text
  elsevier:YOUR_ELSEVIER_KEY
  spring nature:YOUR_SPRINGER_NATURE_KEY
  wiley:YOUR_WILEY_KEY
  siliconflow:YOUR_SILICONFLOW_API_KEY
  ```

- On the SiliconFlow console, choose a Qwen‑VL model (e.g. `Qwen/Qwen-VL-Chat`) and set an
  environment variable, for example:
  ```bash
  # PowerShell example
  $env:QWEN_VL_MODEL = "Qwen/Qwen-VL-Chat"
  ```

- For TDM-related scripts, run from an environment with valid institutional access (IP/VPN)
  to the relevant publishers.

---

## Quick start (LLM_RAG_V3)

All commands below are executed from the repo root.

### 1. Discover fluorinated electrolyte DOIs (OpenAlex)

```bash
cd repo/LLM_RAG_V3/LLM_RAG_V3
python scripts/doi_discovery.py
```

- Uses OpenAlex with a curated journal whitelist and liquid‑electrolyte‑focused queries to
  find relevant DOIs, filtering out solid/polymer electrolytes and electrocatalysis papers.  
- Writes the deduplicated result to `LLM_RAG_V3/data/doi/doi_list_seed.csv`.

### 2. Small-scale pipeline test (recommended first)

```bash
cd repo/LLM_RAG_V3/LLM_RAG_V3
python scripts/run_pipeline.py --mode test --cap_size 10
```

- Uses `src.pipeline_core.TEST_DOIS` as a small multi-publisher test set to run an end‑to‑end
  check: download → parse → chunk → Qwen‑VL extraction (including selected figures).  
- Limits the number of main text/table chunks per paper via `--cap_size` (or
  `--max_chunks_per_paper`); figure chunks are selected via caption heuristics instead of
  random truncation.  
- Writes extraction outputs to `LLM_RAG_V3/data/llm/` and `LLM_RAG_V3/results/llm_rag_outdata/`.

### 3. Full corpus mining

```bash
cd repo/LLM_RAG_V3/LLM_RAG_V3
python scripts/run_pipeline.py --mode full --doi_csv data/doi/doi_list_seed.csv
```

- Iterates over all DOIs in `LLM_RAG_V3/data/doi/doi_list_seed.csv`.  
- Uses publisher TDM APIs and Crossref/OpenAlex to download XML/PDF and parse them into a
  unified JSON representation.  
- Chunks text/tables/figure captions and calls Qwen‑VL (text + selected images) to extract
  fluorinated liquid electrolyte molecules and properties:  
  - leverages PDFs and images from all supported publishers;  
  - pre-filters figures by captions to keep only those likely containing molecular structures,
    HOMO‑LUMO plots, ESP maps, etc.  
- Aggregated outputs are written to `LLM_RAG_V3/data/llm/` and raw run outputs to
  `LLM_RAG_V3/results/llm_rag_outdata/`.

You can then use scripts and data under `LLM_RAG_V3/results`:
- `results/doi_stats/`: DOI spectrum analysis and plotting scripts.  
- `results/clean_data_result/`: iteratively refined data‑cleaning scripts, yielding a cleaned
  list of fluorinated molecules and statistics suitable for downstream RDKit/UNIMOL modeling
  and molecular design.
