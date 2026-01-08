# AutoDFT-Fluoro: High-Throughput Screening Pipeline for Fluorinated Electrolytes

## 📖 Overview
**AutoDFT-Fluoro** is an automated High-Throughput Computational Screening (HTCS) pipeline designed for the discovery and evaluation of fluorinated electrolyte molecules for Li/Na-ion batteries. 

The workflow integrates chemoinformatics and quantum chemistry tools to automate the process from SMILES parsing to high-precision electronic property analysis.

**Key Features:**
*   **Automated Curation**: SMILES parsing, charge validation, and 3D generation.
*   **Global Optimization**: Conformer search via xTB/CREST.
*   **High-Precision DFT**: Automated Gaussian input generation and concurrency scheduling.
*   **Surface Analysis**: Quantitative ESP analysis via Multiwfn.

## ⚙️ Workflow Architecture

The pipeline consists of 5 sequential modules:

1.  **Data Curation**: Validates SMILES, handles charge states, and generates initial 3D structures.
2.  **Conformer Search**: Performs rotamer sampling using **GFN2-xTB** via **CREST** to identify the global minimum.
3.  **Geometry Optimization**: DFT optimization and frequency analysis at **B3LYP-D3(BJ)/6-311+G(d,p)** level.
4.  **Single Point Energy**: High-level energy calculation using **Def2-TZVP**.
5.  **Wavefunction Analysis**: Extracts Molecular Electrostatic Potential (ESP) extrema and dipole moments using **Multiwfn**.

## 📂 Directory Structure

```text
AutoDFT-Fluoro/
├── input_data/                 # Raw input (CSV with Name, SMILES)
├── script/                     # Automation scripts
│   ├── step1_preprocess.py     # Data cleaning & 3D generation
│   ├── step2_run_crest.py      # Conformer search scheduler
│   ├── step3_gen_gaussian.py   # Generate Opt+Freq inputs
│   ├── step3_run_scheduler.py  # Concurrent Gaussian job scheduler
│   ├── step4_gen_sp.py         # Generate SP inputs from Opt logs
│   ├── step4_run_scheduler.py  # Concurrent SP job scheduler
│   └── step5_run_multiwfn.py   # ESP analysis automation
├── data_out/                   # Structured output (auto-generated)
└── requirements.txt            # Python dependencies
```

## 🛠️ Prerequisites

### External Software (Must be in $PATH)
*   **Gaussian 16** (Rev. C.01 or later)
*   **Multiwfn** (>= 3.8 dev)
*   **xTB** (v6.4.1) & **CREST** (v2.11.2) 
    *   *Note: Specific legacy versions recommended for stability on CentOS 7.*

### Python Environment
See `requirements.txt`.

## 🚀 Usage Guide

### Step 1: Preprocessing
Clean data and generate initial XYZ coordinates.
```bash
python script/step1_preprocess.py
```

### Step 2: Conformer Search
Run CREST to find low-energy conformers.
```bash
nohup python script/step2_run_crest.py > step2.log 2>&1 &
```

### Step 3: Geometry Optimization (Opt+Freq)
Generate inputs and schedule concurrent Gaussian jobs (e.g., 6 jobs × 20 cores).
```bash
python script/step3_gen_gaussian.py
nohup python script/step3_run_scheduler.py > step3.log 2>&1 &
```

### Step 4: Single Point Energy (SP)
Extract optimized geometries and run high-level energy calculations.
```bash
python script/step4_gen_sp.py
nohup python script/step4_run_scheduler.py > step4.log 2>&1 &
```

### Step 5: Wavefunction Analysis
Convert checkpoint files and run Multiwfn analysis.
```bash
python script/step5_run_multiwfn.py
```

## 📊 Computational Methodology

| Step | Method / Theory | Basis Set | Solvation (SMD) |
| :--- | :--- | :--- | :--- |
| **Conformer** | GFN2-xTB | N/A | Gas Phase |
| **Optimization** | B3LYP-D3(BJ) | 6-311+G(d,p) | Acetonitrile ($\varepsilon=37.5$) |
| **Single Point** | B3LYP-D3(BJ) | Def2-TZVP | Acetonitrile ($\varepsilon=37.5$) |

```