# Electrolyte_ML_Project

基于检索增强生成（RAG）的电解液候选分子挖掘项目。  
当前主要维护的代码集中在 `LLM_RAG_V2/`，用于从期刊文献中系统挖掘含氟电解液分子及其性质；`LLM_RAG_DATA/` 保存完整挖掘结果与后处理脚本；`old_unused/` 仅保留早期脚本（SMILES 生成、高斯输入等），不再参与当前流水线。

---

## Repository structure

```text
Electrolyte_ML_Project/
├── LLM_RAG_V2/           # RAG-based literature mining pipeline (Step 1)
│   ├── src/              # Core library code (config, publisher_tdm, parsers, ...)
│   ├── scripts/          # CLI entrypoints (doi_discovery, run_pipeline, ...)
│   ├── requirements.txt  # Python dependencies for this module
│   └── README.md         # Module-level detailed documentation
├── LLM_RAG_DATA/         # Exported datasets and post-processing scripts
│   ├── raw/              # Publisher full texts (XML/PDF) from TDM APIs (local only)
│   ├── processed/        # Parsed per-paper JSON (sections/tables/figures)
│   ├── data/             # Literature test sets (molecules / properties)
│   ├── data_clean/       # RDKit-cleaned molecules and features (Step 2.1)
│   └── scripts/          # Data post-processing scripts (RDKit cleaning, etc.)
├── old_unused/           # Early molecule generation / Gaussian input scripts
└── .gitignore
```

> If you only want to run the current pipeline, start from `LLM_RAG_V2/README.md`. This top-level README gives a high-level overview and minimal commands.

---

## Dependencies & setup

- Python ≥ 3.9 (Conda environment recommended).
- Install dependencies from the project root:
  ```bash
  pip install -r LLM_RAG_V2/requirements.txt
  ```
- Create a local `API.txt` in the project root (do **not** commit this file). Example:
  ```text
  elsevier:YOUR_ELSEVIER_KEY
  spring nature:YOUR_SPRINGER_NATURE_KEY
  wiley:YOUR_WILEY_KEY
  siliconflow:YOUR_SILICONFLOW_API_KEY
  ```
- On SiliconFlow, select the Qwen-VL model you want (e.g. `Qwen/Qwen-VL-Chat`) and set the environment variable (PowerShell example):
  ```powershell
  $env:QWEN_VL_MODEL = "Qwen/Qwen-VL-Chat"
  ```
- To run TDM-related scripts, you need network access from an IP/VPN that has subscription rights to the three publishers (Elsevier / Wiley / Springer Nature).
- For Step 2.1 (RDKit cleaning), ensure `rdkit`, `pandas`, and `pyarrow` are available in your Python environment.

---

## Step 1: Literature mining with LLM_RAG_V2

All commands below are executed from the project root `Electrolyte_ML_Project/`. More details are in `LLM_RAG_V2/README.md`.

### 1. Discover DOIs for fluorinated electrolyte papers

```bash
python LLM_RAG_V2/scripts/doi_discovery.py
```

- Uses tailored keyword queries on Crossref to search for liquid electrolytes in Li/Na batteries with fluorinated carbonates, fluorinated ethers, and fluorinated solvent additives.
- Filters mainly 2000–present, and prioritises journals from Elsevier/Wiley/Springer but is not restricted to a single journal.
- Writes or appends results to `LLM_RAG_V2/data/doi_list_seed.csv` with de-duplication.

### 2. Small-scale test run (recommended first)

```bash
python LLM_RAG_V2/scripts/run_pipeline.py --mode test --cap_size 10
```

- Uses a small set of curated DOIs (`src.pipeline_core.TEST_DOIS`) to run the full pipeline:  
  download → parse → chunk → Qwen-VL extraction.
- Limits each paper to at most `--cap_size` (or `--max_chunks_per_paper`) chunks.
- Writes test outputs to:
  - `LLM_RAG_V2/data/literature_testset_molecules_test.jsonl`
  - `LLM_RAG_V2/data/literature_testset_properties_test.jsonl`

### 3. Full-scale mining

```bash
python LLM_RAG_V2/scripts/run_pipeline.py --mode full
```

- Iterates over all DOIs in `LLM_RAG_V2/data/doi_list_seed.csv`.
- Uses publisher TDM APIs to download full texts, parses them into a unified JSON format, chunks text/tables/figures, and calls Qwen-VL (via SiliconFlow) to extract fluorinated electrolyte molecules and their reported properties.
- Aggregates and writes full literature test sets to:
  - `LLM_RAG_V2/data/literature_testset_molecules_full.jsonl`
  - `LLM_RAG_V2/data/literature_testset_properties_full.jsonl`

These JSONL files are mirrored into `LLM_RAG_DATA/data/` as the starting point for downstream cleaning and modelling.

---

## Step 2.1: RDKit-based structure cleaning & feature pre-computation

After Step 1, the mined molecule set still contains salts, polymers and noisy entries. Step 2.1 performs RDKit-based cleaning and basic fluorination feature computation.

### Script location

- `LLM_RAG_DATA/scripts/clean_molecules_rdkit.py`

### What the script does

Given `LLM_RAG_DATA/data/literature_testset_molecules_full.jsonl`, the script:
- filters out entries without SMILES;
- removes obvious polymers/gels/membranes and separator-like species;
- removes salt-like species (e.g. LiPF6, LiFSI, NaPF6, etc.);
- validates SMILES with RDKit, drops molecules that cannot be parsed;
- keeps only organic fluorinated molecules (contain C and F, no metal cations);
- computes basic structural features:
  - counts of F, C, O atoms (`n_F`, `n_C`, `n_O`);
  - `F_C_ratio` and `F_O_ratio`;
  - simple fluorination pattern descriptors (`n_fluorinated_carbons`, `n_CF`, `n_CF2`, `n_CF3`);
- de-duplicates molecules by InChIKey (fallback to SMILES) and aggregates the list of `paper_doi` values where each molecule appears.

### How to run

From the project root `Electrolyte_ML_Project/`:

```bash
python LLM_RAG_DATA/scripts/clean_molecules_rdkit.py
```

Outputs are written to `LLM_RAG_DATA/data_clean/`:
- `molecules_clean.parquet` – main table for downstream modelling (RDKit features included);
- `molecules_clean.jsonl` – JSONL version with one molecule per line.

These cleaned molecules can be directly used to prepare UNIMOL inputs or to compute additional descriptors in later steps.

---

## Data availability (LLM_RAG_DATA)

The full exported datasets produced by Step 1 and Step 2.1 are stored under `LLM_RAG_DATA/` locally. Because the data size is large, a copy is also shared via Quark drive:

- Quark link: https://pan.quark.cn/s/7535bcbbf2bf

Folder structure overview:
- `raw/` – publisher full texts (Elsevier/Springer XML, Wiley PDF). These original PDFs/XML files are under copyright and therefore are **not** shared in the public repository or Quark snapshot.
- `processed/` – parsed JSON per paper, including sections/tables/figures and metadata.
- `data/` – literature-level test sets (molecules/properties) in JSONL.
- `data_clean/` – RDKit-cleaned molecules with fluorination features (output of Step 2.1).

In the public version of this project, the `raw/` directory has been removed; only the processed JSONL/Parquet datasets (`processed/`, `data/`, `data_clean/`) are provided.
If you only need to work with the cleaned molecular set, you can download `data_clean/molecules_clean.parquet` from the Quark share and skip running the full LLM pipeline.

---

## Old scripts

The `old_unused/` directory preserves earlier scripts for molecule generation, Gaussian input creation, and batch SMILES utilities. They are kept only for historical reference and are not used by the current RAG pipeline or RDKit cleaning workflow.

