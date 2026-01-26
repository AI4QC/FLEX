# Modular MD Pipeline (AutoMD)

This folder contains a modularized version of the AutoMD workflow.  
The goal is to separate **engine‑agnostic core steps** (file conversion, box building, job control) from **engine‑specific backends** (here: GROMACS + Slurm), so that new MD codes can be plugged into the same pipeline with minimal changes.

## Components

- `config.py`  
  Central configuration of project paths, logging file, queue limits, and basic MD parameters (e.g. `N_MOLECULES`, `CHECK_INTERVAL`).

- `job_utils.py`  
  Generic utilities for:
  - running shell commands with logging (`run_cmd`),
  - querying the number of running jobs from Slurm (`get_running_jobs_count`).
  These functions do not depend on any specific MD code.

- `molecule_prep.py`  
  Core molecular preparation:
  - converts single‑molecule `.xyz` → `.mol2` / `.pdb` via Open Babel,
  - operates purely on files and can be reused by any MD backend (GROMACS, LAMMPS, OpenMM, etc.).

- `packmol_utils.py`  
  Engine‑agnostic box construction:
  - estimates a cubic box length from molecular mass and a target density,
  - uses Packmol to place `N_MOLECULES` copies of the molecule into the box,
  - converts Packmol output to `system_init.gro` and fixes the box vectors.

- `gromacs_backend.py`  
  GROMACS + Slurm specific backend:
  - copies `.mdp` templates from `AutoMD/templates`,
  - post‑processes the GROMACS topology (`{mol_name}_GMX.top` → `topol.top`) for `N_MOLECULES`,
  - generates a `run.slurm` script that performs EM → NVT → NPT → production using `gmx_mpi`.
  This file can be replaced or complemented by other backends (e.g. `lammps_backend.py`) without touching the core modules.

- `pipeline_main.py`  
  High‑level daemon that:
  - scans `input_xyz/` for `.xyz` molecules,
  - enforces a maximum number of concurrent jobs using `get_running_jobs_count`,
  - for each new molecule directory in `work_dir/`, calls:
    1. `prepare_mol_files` (XYZ → MOL2/PDB),
    2. `build_box_with_packmol` (box construction and `system_init.gro`),
    3. backend‑specific functions from `gromacs_backend` to prepare topology, `.mdp` files, and Slurm script,
    4. submits the job with `sbatch`,
  - marks each system with `SUBMITTED.flag` or `ERROR.flag`.

## Usage (current GROMACS backend)

From the `AutoMD` project root:

```bash
cd /path/to/AutoMD
python scripts/pipeline/pipeline_main.py
```

The script assumes the same external tools and environment as the original `01_build_and_submit.py` (Slurm, GROMACS, Packmol, Open Babel, Antechamber/ACPYPE, and RDKit).

## Extending to Other MD Codes

To support another MD engine:

1. Implement a new backend file (e.g. `lammps_backend.py`) that:
   - takes `system_init.gro` or PDB as input,
   - generates the engine‑specific input files,
   - defines how to run/submit the simulation (Slurm or local).
2. Update `pipeline_main.py` to select the backend (e.g. via a command‑line argument) and plug it into the same sequence after `build_box_with_packmol`.

In this design, the **core preparation and box‑building logic is shared**, while only the backend module changes between different MD packages.

