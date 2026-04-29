# AutoMD

AutoMD is an automated molecular dynamics workflow for batch preparation, submission, monitoring, and post-processing of small-molecule liquid simulations on `SLURM + GROMACS + ACPYPE` environments.

It is designed for the common HPC use case where many molecules must be processed with a consistent workflow: structure normalization, topology generation, box building, job submission, property extraction, and CSV aggregation.

## Overview

AutoMD currently provides:

- Batch discovery of molecular inputs from `AutoMD/input/`
- Structure conversion to PDB from `.smi`, `.xyz`, `.mol`, `.mol2`, and `.pdb`
- Topology generation with ACPYPE using `GAFF2 + AM1-BCC`
- Automatic box-size estimation from target density and molecule count
- Automated SLURM script generation and queued submission
- Persistent pipeline state for restart-safe batch execution
- Stage-aware restart for interrupted SLURM jobs using existing GROMACS checkpoints
- Failed-job CSV reporting and concise queue progress display
- Extraction of core thermodynamic properties from completed GROMACS runs
- Optional re-analysis of finished trajectories for `SelfDiffusion` and RDF-derived metrics
- Optional SMILES retrieval from PubChem using a list of molecule names

## Repository Layout

```text
AutoMD/
|- README.md
|- requirements.txt
|- input/          # input molecules and optional helper files
|- output/         # global logs and aggregated CSV results
|- work_dir/       # per-molecule working directories
`- scripts/
   |- main.py
   |- config.py
   |- env_checker.py
   |- input_utils.py
   |- md_builder.py
   |- mol_parser.py
   |- pipeline_manager.py
   |- property_analyzer.py
   `- result_extractor.py
```

Runtime directories are created automatically if they do not exist.

### Script Roles

- `main.py`: unified CLI entry point for `run`, `analyze`, and `fetch-smi`
- `config.py`: global paths, logging, and core runtime configuration
- `env_checker.py`: environment validation for required external executables
- `input_utils.py`: PubChem-based SMILES fetching utilities
- `md_builder.py`: MDP generation, topology assembly, box building, and SLURM script writing
- `mol_parser.py`: input parsing and conversion of supported molecular formats to PDB
- `pipeline_manager.py`: task discovery, queue orchestration, job submission, monitoring, and result aggregation
- `property_analyzer.py`: post-processing of completed trajectories, including MSD and RDF analysis
- `result_extractor.py`: parsing of extracted logs and writing per-molecule summary CSV files

## What The Code Does

The pipeline launched from `scripts/main.py` has three entry modes:

- `run`: prepare systems, generate SLURM jobs, submit them, monitor progress, and aggregate results
- `analyze`: re-analyze completed `work_dir/` trajectories and regenerate summary CSV files
- `fetch-smi`: query PubChem and write a batch `.smi` file from a list of molecule names

The default `run` workflow is:

1. Check the required command-line environment.
2. Scan `input/` for new molecules.
3. Convert each input to PDB.
4. Generate GAFF2 topology with ACPYPE.
5. Estimate the simulation box from `NUM_MOLS` and `TARGET_DENSITY`.
6. Generate `em.mdp`, `nvt.mdp`, and `md.mdp`.
7. Write and submit a SLURM script.
8. Persist job state so the launcher can be restarted safely.
9. Extract `Density`, `Potential`, `Enthalpy`, `Temperature`, and `Volume`.
10. Write per-molecule, failure, and global CSV summaries.

## Supported Inputs

Supported molecular input formats:

- `.smi`
- `.xyz`
- `.mol`
- `.mol2`
- `.pdb`

Input conventions:

- A `.smi` file may contain multiple molecules, one per line, in the form `SMILES name`
- If no name is given in a `.smi` line, AutoMD uses `file_stem_line_number`
- Molecule names are sanitized automatically for safe directory and job naming
- Duplicate names are disambiguated with suffixes such as `_2`, `_3`, and so on
- For `.xyz`, AutoMD first tries the second-line comment as the molecule name
- If the `.xyz` comment is numeric, AutoMD falls back to a formula inferred from atom counts
- Molecules listed in `AutoMD/input/skip_molecules.txt` are skipped

## Installation

### Python Dependencies

```bash
cd AutoMD
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Current Python dependencies:

- `numpy`
- `pandas`
- `rdkit-pypi`

Conda is also fine if that is the standard environment on your cluster.

### External Dependencies

AutoMD also requires external tools that are not installed through `requirements.txt`:

- `GROMACS` with `gmx_mpi`
- `ACPYPE`
- `Antechamber`
- `Open Babel` with `obabel`
- `SLURM` with `sbatch` and `squeue`
- `mpirun`

At startup, AutoMD explicitly checks:

- `antechamber`
- `acpype`
- `obabel`

It also attempts to load GROMACS using the command configured in `scripts/config.py`.

## Configuration

The main configuration lives in `AutoMD/scripts/config.py`.

Important defaults:

- `NUM_MOLS = 500`
- `TARGET_DENSITY = 0.85`
- `MAX_CONCURRENT_JOBS = 90`
- `GMX_MODULE = "spack load gromacs@2024.1"`

Cluster-specific SLURM settings are defined in `AutoMD/scripts/md_builder.py`, including:

- partition name
- node and task counts
- OpenMP settings
- `mpirun` / `gmx_mpi` launch pattern

These values should be reviewed before production use on a different HPC system.

## Quick Start

### 1. Create the input directory and add molecules

If `AutoMD/input/` does not exist yet, it will be created automatically. Place one or more molecular files there, for example:

```text
AutoMD/input/
|- dme.smi
|- ec.xyz
`- emc.mol2
```

Example `.smi` content:

```text
COCCOC dme
CCOC(=O)OC emc
```

Optional skip list:

```text
AutoMD/input/skip_molecules.txt
```

with one molecule name per line.

### 2. Run the full pipeline

From the repository root:

```bash
python AutoMD/scripts/main.py run
```

`run` is also the default command:

```bash
python AutoMD/scripts/main.py
```

Useful runtime options:

```bash
python AutoMD/scripts/main.py run --poll-interval 30
python AutoMD/scripts/main.py run --retry-failed
```

- Restarting the same `run` command will reload `AutoMD/output/pipeline_state.json`
- Interrupted SLURM jobs are treated as resumable when the system files already exist
- `--retry-failed` is intended for cases where you have already fixed the root cause and want failed molecules rebuilt or requeued

### 3. Re-analyze completed trajectories

This mode re-generates analysis outputs from existing `work_dir/` trajectories without rebuilding systems or submitting new jobs.

```bash
python AutoMD/scripts/main.py analyze --begin-ps 2000
```

To reduce sampling frequency for faster MSD/RDF analysis:

```bash
python AutoMD/scripts/main.py analyze --begin-ps 2000 --sample-dt 20
```

If `msd.xvg`, `rdf.xvg`, `energy_*.log`, or per-molecule `Properties_Summary.csv` already exist and you only need to rebuild the global summary CSV without rerunning GROMACS analysis:

```bash
python AutoMD/scripts/main.py analyze --collect-only
```

### 4. Build a batch SMILES file from PubChem

Prepare a text file containing one molecule name per line, then run:

```bash
python AutoMD/scripts/main.py fetch-smi \
  --names-file AutoMD/input/common_electrolytes.txt \
  --output AutoMD/input/common_electrolytes.smi \
  --overwrite
```

To request canonical rather than isomeric SMILES:

```bash
python AutoMD/scripts/main.py fetch-smi \
  --names-file AutoMD/input/common_electrolytes.txt \
  --output AutoMD/input/common_electrolytes.smi \
  --canonical \
  --overwrite
```

## Outputs

Each molecule gets its own working directory:

```text
AutoMD/work_dir/<molecule_name>/
```

Typical per-molecule outputs include:

- `md.xtc`
- `md.tpr`
- `md.edr`
- `md.gro`
- `md.cpt`
- `md.log`
- `system.top`
- `Density.xvg`
- `Potential.xvg`
- `Enthalpy.xvg`
- `Temperature.xvg`
- `Volume.xvg`
- `msd.xvg`
- `rdf.xvg`
- `Properties_Summary.csv`

Global outputs are written to:

```text
AutoMD/output/
```

including:

- `Master_Results.csv`
- `Failed_Results.csv`
- `pipeline_state.json`
- `pipeline_monitor.log`

Each work directory also records per-job execution state in:

- `job_state.txt`

## Current Result Summary

The current reusable snapshot contains `623` rows in `AutoMD/output/Master_Results.csv`. The pipeline state records `625` completed jobs, with the small difference caused by entries that finished workflow bookkeeping but still need final property collection or re-analysis.

The remaining molecules are mainly pending, running, queued, or waiting for analysis. They are not treated as final chemical failures. The observed reduction in available MD property rows is therefore caused by incomplete or interrupted HPC workflow stages rather than by systematic molecular invalidity.

## Reported Properties

Core extracted properties:

- `Density` in `kg/m^3`
- `Potential` in `kJ/mol`
- `Enthalpy` in `kJ/mol`
- `Temperature` in `K`
- `Volume` in `nm^3`

Additional post-analysis properties:

- `SelfDiffusion` in `1e-5 cm^2/s`
- `RDF_FirstPeak_r` in `nm`
- `RDF_FirstPeak_g` in dimensionless units
- `RDF_FirstMinimum_r` in `nm`
- `RDF_CoordinationNumber` in dimensionless units

CSV summaries use the `*_Mean`, `*_Err`, and `*_Unit` convention.

## Notes

- AutoMD is currently written for Linux/HPC environments and relies on `/bin/bash`
- `run` requires a functioning SLURM environment
- `fetch-smi` requires network access to PubChem
- If your cluster does not use `gmx_mpi`, update both `scripts/config.py` and `scripts/md_builder.py`
- The current ACPYPE call fixes the net charge to `0`; charged systems require code changes before use

## Extending AutoMD

The current implementation is organized around clear module boundaries, so adding new simulation backends such as LAMMPS or VASP AIMD is straightforward in principle.

A typical extension path is:

- add a new builder module analogous to `md_builder.py` to generate backend-specific input files and job scripts
- extend `pipeline_manager.py` so the pipeline can dispatch different backends cleanly
- add backend-specific parsers and analyzers analogous to `result_extractor.py` and `property_analyzer.py`
- keep `main.py` as the unified CLI entry point, while exposing backend selection through configuration or subcommands

In practice, the easiest way to scale the project is to preserve the current separation between input parsing, system building, job orchestration, and result analysis, and then implement each new engine as an additional backend layer rather than mixing engine-specific logic throughout the codebase.
