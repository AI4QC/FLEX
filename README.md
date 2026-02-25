# Electrolyte_ML_Project

Full‑stack AI4Electrolyte project for fluorinated liquid electrolyte discovery:  
from **literature mining → molecular space expansion → DFT/MD simulations → screening & active learning**.

The repository contains several sub‑projects that together form an end‑to‑end AI4S workflow.

---

## Overall workflow and status

High‑level stages (corresponding to the schematic “Research Insight → Chemical Space Expansion →  
Active Learning Loop → Screening”):

1. **Literature mining (RAG + multimodal LLM)** – `LLM_RAG_V3/`  
   Mine fluorinated liquid electrolyte molecules and properties from text + figures and build a
   cleaned seed set (currently 719 molecules). **Status: done.**

2. **Methodology & ML insight mining from literature** – built on `LLM_RAG_V3/` (designing)  
   Use LLMs on method sections to extract and summarize commonly used **featurizations** (e.g. ECFP,
   graph descriptors), **models** (RF, XGBoost, GNN, etc.), **targets** (conductivity, stability,
   HOMO/LUMO, …) and **metrics** (R², MAE, RMSE). These insights guide our own ML pipeline choices.  
   **Status: in progress.**

3. **Molecular space expansion (LLM + rules + PubChem)** – `Molecular_Space_Expansion/`  
   Starting from the seed set, generate additional realistic electrolyte candidates with Qwen
   (SiliconFlow), filter with simple chemistry rules and PubChem queries, and produce a curated
   candidate pool for downstream physics simulations. **Status: done.**

4. **ML modeling and active‑learning design** – cross‑cutting (will connect all modules)  
   Turn the methodology insights into concrete **feature pipelines** and **baseline models**, then
   design active‑learning loops that select informative / promising candidates based on the current
   model and available DFT/MD labels. **Status: in progress.**

5. **High‑throughput DFT screening** – `AutoDFT/`  
   Run automated xTB + DFT workflows to obtain key electronic‑structure descriptors (HOMO/LUMO,
   ESP extrema, dipole moments, etc.) for selected candidates. **Status: in progress.**

6. **MD property evaluation (density / viscosity, etc.)** – `AutoMD/`  
   Build liquid boxes and run GROMACS MD to estimate density and viscosity for promising
   molecules under realistic conditions. **Status: in progress.**

![AI4Electrolyte workflow](Molecular_Space_Expansion/Scheme.png)


Together these stages form a **full‑stack AI4Electrolyte workflow** from literature to screened
electrolyte candidates ready for experimental follow‑up.

---

## Repository layout

```text
Electrolyte_ML_Project/
├─ LLM_RAG_V3/                # Fluorinated electrolyte RAG + multimodal LLM pipeline
├─ Molecular_Space_Expansion/ # Molecular space expansion module (LLM + RDKit + PubChem)
├─ AutoDFT/                   # AutoDFT-Fluoro: high-throughput DFT workflow
├─ AutoMD/                    # Automated GROMACS MD pipeline for liquid properties
├─ old_unused/                # Early molecule-generation / Gaussian scripts (reference only)
└─ .gitignore
```

Key entry points:

- `LLM_RAG_V3/README.md` – details for the literature RAG + multimodal extraction pipeline.  
- `Molecular_Space_Expansion/README.md` – molecular space expansion README and script guide.  
- `AutoDFT/README.md` – AutoDFT-Fluoro workflow for xTB/DFT/ESP analysis.  
- `AutoMD/README.md` – MD automation for density/viscosity screening.

---

## Dependencies & setup (shared)

- Python ≥ 3.9 (Conda environment recommended).  
- From the repo root, install the core LLM/RAG + chemistry stack:
  ```bash
  pip install -r LLM_RAG_V3/requirements.txt
  ```
- For molecular space expansion, you can also install via:
  ```bash
  pip install -r Molecular_Space_Expansion/requirements.txt
  ```
- For DFT/MD workflows, see `AutoDFT/requirements.txt` and `AutoMD/requirements.txt`, and ensure
  external software (Gaussian, xTB/CREST, Multiwfn, GROMACS, etc.) is available on your system.

API keys and model configuration for the literature‑mining and LLM components follow
`LLM_RAG_V3/README.md`:

- Create an `API.txt` file under `LLM_RAG_V3/` (not tracked by git) with publisher and LLM keys.  
- Choose a Qwen/Qwen‑VL model on SiliconFlow and set the corresponding environment variable.

---

## Quick start: from literature to candidate pool

1. **Run the literature‑mining pipeline**  
   From the repo root:
   ```bash
   cd LLM_RAG_V3
   python scripts/doi_discovery.py
   python scripts/run_pipeline.py --mode full --doi_csv results/doi/doi_list_seed.csv
   ```
   This produces the cleaned seed file:
   `LLM_RAG_V3/results/clean_data_result/fluorinated_electrolytes_clean.jsonl`.

2. **Run molecular space expansion**
   ```bash
   cd /path/to/Electrolyte_ML_Project-llmragv3_upload
   python Molecular_Space_Expansion/run_phase1.py \
     --seed-jsonl LLM_RAG_V3/results/clean_data_result/fluorinated_electrolytes_clean.jsonl \
     --data-dir Molecular_Space_Expansion/data \
     --max-new 5000
   ```
   The final candidate table will be written to:
   `Molecular_Space_Expansion/data/candidates_with_feasibility.csv`.

3. **(In progress) DFT/MD and active learning**
   - Use `AutoDFT/` to compute high‑fidelity quantum descriptors for selected candidates.  
   - Use `AutoMD/` to evaluate liquid‑phase properties.  
   - Integrate these labels into ML models and active‑learning loops (design under development).

As the project evolves, this root README is intended to remain a concise overview; implementation
details live in the sub‑project READMEs.

