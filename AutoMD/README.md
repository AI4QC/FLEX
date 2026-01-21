# Overview

This repository provides an automated workflow for building and submitting GROMACS molecular dynamics (MD) jobs on a specific HPC cluster.  
The automation scripts are written to match the requirements and software layout of the author’s supercomputing platform (Slurm queue `q_ysuan`, `spack`-managed GROMACS, and a `conda` environment).  
You **must** adapt paths, modules, queue names, and environment settings to your own system before production use.

The workflow:
- builds single-component liquid boxes from input `.xyz` molecules using Packmol and Open Babel,
- generates GAFF2-based GROMACS topologies via Antechamber/ACPYPE,
- submits a four-stage MD protocol (EM → NVT → NPT → Production) through Slurm,
- post-processes trajectories to estimate equilibrium density and viscosity.

# Repository Structure

- `scripts/01_build_and_submit.py`  
  Daemon-like launcher that:
  - scans `input_xyz/` for `.xyz` molecules,
  - generates `.mol2`/`.pdb` (Open Babel),
  - builds GAFF2 topologies (Antechamber + ACPYPE),
  - packs a liquid box with Packmol and converts it to `system_init.gro`,
  - copies `.mdp` templates and prepares `topol.top` with `N_MOLECULES`,
  - writes a Slurm script `run.slurm` and submits jobs via `sbatch`.

- `scripts/02_analyze_results.py`  
  Post-processing script that:
  - loops over simulation directories in `work_dir/`,
  - uses `gmx_mpi energy` on `prod.edr` to extract density and pressure-based viscosity-related data,
  - computes a simple time-average (density after an initial equilibration window; last 10% of viscosity data),
  - writes a summary CSV `results_summary.csv` at the project root.

- `templates/*.mdp`  
  GROMACS input parameter files for:
  - `em.mdp` – energy minimization,  
  - `nvt.mdp` – NVT equilibration at target temperature,  
  - `npt.mdp` – NPT equilibration to target pressure,  
  - `prod.mdp` – production run with output settings suitable for viscosity analysis.

- `input_xyz/` (to be created by the user)  
  Directory containing input single-molecule `.xyz` files. Each file defines one molecular species; the pipeline builds a pure liquid of this species.

- `work_dir/`  
  Automatically populated directory where each molecule gets its own subdirectory containing topology, coordinate, log, and result files.

# MD Protocol Summary

For each input molecule (one `.xyz` file):

1. **Box construction**
   - Convert `.xyz` → `.mol2` and `.pdb` (`obabel`).
   - Use Antechamber (GAFF2, AM1-BCC charges) and ACPYPE to generate GROMACS-compatible topology files.
   - Estimate box size for a target initial density (~0.8 g/cm³) and given number of molecules (`N_MOLECULES` in `01_build_and_submit.py`).
   - Build a cubic periodic box with Packmol containing `N_MOLECULES` copies of the molecule.
   - Convert Packmol output to `system_init.gro` with Open Babel and enforce the intended box dimensions.

2. **Simulation stages (GROMACS)**
   - **EM**: energy minimization using `em.mdp`, starting from `system_init.gro`.
   - **NVT**: constant volume/temperature equilibration at `298.15 K` using `nvt.mdp`.
   - **NPT**: constant pressure/temperature equilibration to `1 bar` using `npt.mdp`.
   - **Production**: long NPT production run (50 ns with `dt = 0.002 ps`, i.e. 25,000,000 steps) using `prod.mdp`.

3. **Job submission**
   - A Slurm script (`run.slurm`) is generated for each system, including:
     - job name `MD_{mol_name}`,
     - partition `q_ysuan`,
     - 64 MPI ranks (`-n 64`),
     - loading GROMACS via `spack` and activating a `conda` environment `md_lab`,
     - sequential execution of EM → NVT → NPT → Production with `gmx_mpi grompp` and `mpirun gmx_mpi mdrun`.
   - Jobs are submitted with `sbatch`.  
     The launcher enforces a maximum number of concurrent jobs by monitoring `squeue`.

4. **Analysis**
   - After simulations finish, `scripts/02_analyze_results.py` is run from the project root.
   - For each system with a `prod.edr` file:
     - `gmx_mpi energy` extracts density vs. time into `density.xvg`.
     - A simple average of the density after the first 100 frames is taken as the equilibrium density.
     - `gmx_mpi energy -vis` is used with `Pressure` to generate viscosity-related data;  
       the script uses the mean of the last 10% of data as a rough viscosity estimate.
   - All results are aggregated into `results_summary.csv`.

# Requirements and Dependencies

You should adapt and verify all dependencies for your own environment. The current scripts assume:

- **Scheduler / environment**
  - Slurm (`sbatch`, `squeue`),
  - `spack` with GROMACS 2024.1 installed (`spack load gromacs@2024.1`),
  - a `conda` environment named `md_lab` containing required Python and CLI tools.

- **CLI tools**
  - GROMACS (`gmx_mpi`),
  - Packmol (`packmol` on `$PATH`),
  - Open Babel (`obabel`),
  - Antechamber (part of AmberTools),
  - ACPYPE.

- **Python packages**
  - `rdkit`,
  - `numpy`,
  - `pandas`.

Please review `scripts/01_build_and_submit.py` and `scripts/02_analyze_results.py` and adjust:
- queue name, node/rank settings, and `SBATCH` options,
- module/`spack`/`conda` commands,
- paths to external tools,
to match your local supercomputing platform.

# Usage

1. **Prepare inputs**
   - Create an `input_xyz/` directory at the project root.
   - Place one or more `.xyz` files inside, each representing a single molecule.  
     The file name (without extension) will be used as the molecule name.

2. **Configure parameters**
   - In `scripts/01_build_and_submit.py`:
     - adjust `MAX_CONCURRENT_JOBS` to your cluster’s policy,
     - set `N_MOLECULES` to the number of molecules you want in the box,
     - modify `TARGET_TEMP`, Slurm options, and environment loading commands as needed.
   - If necessary, fine-tune `templates/*.mdp` (time step, run length, thermostat/barostat, output frequency, etc.).

3. **Launch the build-and-submit daemon**
   - On a login or submission node:
     ```bash
     cd /path/to/AutoMD
     python scripts/01_build_and_submit.py
     ```
   - The script will:
     - periodically scan `input_xyz/` for new `.xyz` files,
     - start preparing systems and submitting jobs,
     - respect the `MAX_CONCURRENT_JOBS` limit using `squeue -u $USER`.

4. **Run analysis after simulations complete**
   - After all jobs have finished (or when you want to analyze partial results):
     ```bash
     cd /path/to/AutoMD
     python scripts/02_analyze_results.py
     ```
   - A CSV summary file `results_summary.csv` will be generated with columns:
     - `Molecule`,
     - `Density (kg/m3)`,
     - `Viscosity (Est.)`.

# Notes and Caveats

- The viscosity values are **rough estimates** based on GROMACS’s `-vis` option and a simple averaging scheme;  
  for quantitative work, a more careful Green–Kubo analysis and convergence checks are recommended.
- The initial density and box size are approximate and based on an assumed density;  
  final densities are taken from the production run.
- The pipeline assumes **single-component liquids** built from one molecule type per `.xyz` file.
- All Slurm and environment settings are tailored to the author’s HPC system and are likely **not** directly portable.

# MDP Templates

Below are the GROMACS `.mdp` templates used in this workflow. You can copy and customize them as needed.

## `templates/em.mdp`

```ini
integrator  = steep
emtol       = 100.0
emstep      = 0.01
nsteps      = 50000

nstlist         = 10
cutoff-scheme   = Verlet
ns_type         = grid
coulombtype     = PME
rcoulomb        = 1.0
rvdw            = 1.0
pbc             = xyz
```

## `templates/nvt.mdp`

```ini
title       = NVT equilibration
define      = -DPOSRES
integrator  = md
nsteps      = 50000
dt          = 0.002

nstxout-compressed  = 1000
nstenergy           = 1000

rlist       = 1.0
coulombtype = PME
rcoulomb    = 1.0
rvdw        = 1.0
pbc         = xyz

tcoupl      = V-rescale
tc-grps     = System
tau_t       = 0.1
ref_t       = 298.15

gen_vel     = yes
gen_temp    = 298.15
```

## `templates/npt.mdp`

```ini
title       = NPT equilibration
integrator  = md
nsteps      = 1000000
dt          = 0.002

nstxout-compressed  = 5000
nstenergy           = 5000

coulombtype = PME
rcoulomb    = 1.0
rvdw        = 1.0

tcoupl      = V-rescale
tc-grps     = System
tau_t       = 0.1
ref_t       = 298.15

pcoupl      = Berendsen
pcoupltype  = isotropic
tau_p       = 0.5
ref_p       = 1.0
compressibility = 4.5e-5

gen_vel     = no
```

## `templates/prod.mdp`

```ini
title       = Production Run
integrator  = md
nsteps      = 25000000
dt          = 0.002

; Output control (important for viscosity)
nstxout-compressed  = 5000
nstenergy           = 500
nstlog              = 5000

coulombtype = PME
rcoulomb    = 1.0
rvdw        = 1.0

; Temperature coupling
tcoupl      = Nose-Hoover
tc-grps     = System
tau_t       = 1.0
ref_t       = 298.15

; Pressure coupling
pcoupl      = Parrinello-Rahman
pcoupltype  = isotropic
tau_p       = 3.0
ref_p       = 1.0
compressibility = 4.5e-5
```

