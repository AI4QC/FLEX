# Molecular Space Expansion

This module builds an enlarged, curated molecular space of fluorinated liquid electrolyte
candidates, starting from literature‑derived seed molecules and generating new structures
with an LLM plus simple chemistry rules.

It is one stage in the overall AI4Electrolyte workflow:
literature mining → molecular space expansion → DFT/MD simulation and screening.

---

## Components

- `data/`
  - `base_molecules_canonical.jsonl` – canonicalized seed molecules with basic descriptors.
  - `expanded_candidates_raw.jsonl` – raw LLM‑generated candidates before final filtering.
  - `candidates_with_feasibility.csv` – final candidate table with rule flags and coarse
    commercial availability information.
  - `pubchem_cache.json` – cached PubChem query results (CAS, vendor hints), created on demand.

- `scripts/`
  - `phase1_config.py` – configuration (paths, RDKit thresholds, PubChem and LLM settings).
  - `phase1_io.py` – load seed JSONL and write JSONL / CSV outputs.
  - `phase1_rdkit_utils.py` – SMILES canonicalization and simple rule‑based filters
    (element set, MW and atom‑count windows, basic sanitization).
  - `phase1_llm_expansion.py` – calls Qwen (via SiliconFlow + `LLM_RAG_V3/src/llm_siliconflow.py`)
    to propose new electrolyte‑like molecules from seed batches.
  - `phase1_commercial_check.py` – PubChem queries (via `pubchempy`) and simple commercial
    availability / CAS tagging with a JSON cache.
  - `phase1_molecule_space.py` – main driver that ties everything together: load seeds,
    expand with LLM, deduplicate, re‑filter, add commercial info, and write the final CSV.

- Top‑level helper
  - `run_phase1.py` – thin entry script that simply calls `phase1_molecule_space.main` so
    you can run the workflow from the project root.

---

## How to run

From the **repository root**:

```bash
python Molecular_Space_Expansion/run_phase1.py \
  --seed-jsonl LLM_RAG_V3/results/clean_data_result/fluorinated_electrolytes_clean.jsonl \
  --data-dir Molecular_Space_Expansion/data \
  --max-new 5000
```

Main options (forwarded to `phase1_molecule_space.py`):

- `--seed-jsonl` – path to the seed JSONL file from the literature mining stage.  
- `--data-dir` – directory for all outputs and caches (default:
  `Molecular_Space_Expansion/data`).  
- `--skip-llm` – only process existing seeds, no LLM expansion.  
- `--max-new` – cap the number of LLM‑generated new candidates.  
- `--model` – override the default Qwen model name.  
- `--skip-commercial` – skip PubChem availability checks.

---

## Environment

- Python ≥ 3.9 (Conda recommended).  
- Install packages from the project root:
  ```bash
  pip install -r Molecular_Space_Expansion/requirements.txt
  ```
- `rdkit` is usually best installed via Conda, for example:
  ```bash
  conda create -n ai4electrolyte python=3.10
  conda activate ai4electrolyte
  conda install -c conda-forge rdkit
  pip install -r Molecular_Space_Expansion/requirements.txt
  ```
- A SiliconFlow API key and Qwen model configuration are required; follow the instructions
  in `LLM_RAG_V3/README.md` for `API.txt` and environment variables.

