# script/pipeline_manager.py
import os
import sys
import time
import subprocess
import re
import pandas as pd
from pathlib import Path

from config import logger, INPUT_DIR, WORK_DIR, OUTPUT_DIR, MAX_CONCURRENT_JOBS, SKIP_LIST_FILE
from mol_parser import MoleculeParser
from md_builder import MDBuilder
from result_extractor import ResultExtractor
from property_analyzer import PropertyAnalyzer

class PipelineManager:
    def __init__(self):
        self.jobs_state = {}
        self.master_csv = OUTPUT_DIR / "Master_Results.csv"
        self.skip_names = set()

    @staticmethod
    def _sanitize_name(name: str) -> str:
        cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", name.strip())
        cleaned = cleaned.strip("._-")
        return cleaned or "molecule"

    @classmethod
    def _split_smi_entries(cls, smi_path: Path):
        entries = []
        with open(smi_path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f, start=1):
                text = line.strip()
                if not text or text.startswith("#"):
                    continue
                parts = text.split()
                smiles = parts[0]
                raw_name = " ".join(parts[1:]) if len(parts) > 1 else f"{smi_path.stem}_{idx}"
                mol_name = cls._sanitize_name(raw_name)
                entries.append((mol_name, smiles, idx))
        return entries

    @staticmethod
    def _build_formula_from_xyz(xyz_path: Path) -> str:
        counts = {}
        try:
            with open(xyz_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
            natoms = int(lines[0].strip())
            atom_lines = lines[2:2 + natoms]
            for line in atom_lines:
                parts = line.split()
                if not parts:
                    continue
                elem = parts[0].strip()
                if not elem:
                    continue
                elem = elem[0].upper() + elem[1:].lower()
                counts[elem] = counts.get(elem, 0) + 1
        except Exception:
            return ""

        if not counts:
            return ""

        # Hill notation: C, H, then others alphabetically.
        order = []
        if "C" in counts:
            order.append("C")
        if "H" in counts:
            order.append("H")
        order.extend(sorted([e for e in counts.keys() if e not in {"C", "H"}]))

        formula = ""
        for elem in order:
            n = counts[elem]
            formula += f"{elem}{n if n > 1 else ''}"
        return formula

    @classmethod
    def _infer_xyz_name(cls, xyz_path: Path) -> str:
        """
        Infer a usable molecule name from XYZ:
        1) Use comment-line text when it is not a plain number.
        2) Otherwise use chemical formula built from atom symbols.
        3) Fallback to file stem.
        """
        try:
            with open(xyz_path, "r", encoding="utf-8") as f:
                _ = f.readline()
                comment = f.readline().strip()
            if comment:
                try:
                    float(comment.replace("D", "E"))
                except ValueError:
                    return cls._sanitize_name(comment)
        except Exception:
            pass

        formula = cls._build_formula_from_xyz(xyz_path)
        if formula:
            return cls._sanitize_name(formula)
        return cls._sanitize_name(xyz_path.stem)

    def get_slurm_running_jobs(self):
        try:
            user = os.environ.get('USER', 'root')
            res = subprocess.run(['squeue', '-u', user, '--format=%j', '--noheader'],
                                 capture_output=True, text=True, check=True)
            return[line.strip().replace('gmx_', '') for line in res.stdout.split('\n') if line.strip().startswith('gmx_')]
        except Exception:
            return[]

    def load_skip_names(self):
        names = set()
        if SKIP_LIST_FILE.exists():
            with open(SKIP_LIST_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    text = line.strip()
                    if not text or text.startswith("#"):
                        continue
                    names.add(self._sanitize_name(text))
        self.skip_names = names

    def scan_inputs(self):
        self.load_skip_names()
        input_files = list(INPUT_DIR.glob("*.*"))
        used_names = set(self.jobs_state.keys())
        existing_smi_entries = set()
        existing_file_entries = set()

        for info in self.jobs_state.values():
            src_file = info.get("file")
            if not src_file:
                continue
            src_path = str(Path(src_file).resolve())
            if "source_line" in info:
                existing_smi_entries.add((src_path, info["source_line"]))
            else:
                existing_file_entries.add(src_path)

        for f in input_files:
            suffix = f.suffix.lower()
            if suffix not in ['.smi', '.mol', '.mol2', '.pdb', '.xyz']:
                continue

            if suffix == ".smi":
                src_path = str(f.resolve())
                for mol_name, smiles, idx in self._split_smi_entries(f):
                    smi_key = (src_path, idx)
                    if smi_key in existing_smi_entries:
                        continue
                    unique_name = mol_name
                    n = 2
                    while unique_name in used_names:
                        unique_name = f"{mol_name}_{n}"
                        n += 1
                    if unique_name not in self.jobs_state:
                        self.jobs_state[unique_name] = {
                            "file": f,
                            "status": "SKIPPED" if unique_name in self.skip_names else "PENDING",
                            "smiles": smiles,
                            "source_line": idx,
                        }
                        used_names.add(unique_name)
                        existing_smi_entries.add(smi_key)
                continue

            src_path = str(f.resolve())
            if src_path in existing_file_entries:
                continue

            if suffix == ".xyz":
                mol_name = self._infer_xyz_name(f)
            else:
                mol_name = self._sanitize_name(f.stem)
            unique_name = mol_name
            n = 2
            while unique_name in used_names:
                unique_name = f"{mol_name}_{n}"
                n += 1
            if unique_name not in self.jobs_state:
                self.jobs_state[unique_name] = {
                    "file": f,
                    "status": "SKIPPED" if unique_name in self.skip_names else "PENDING",
                }
                used_names.add(unique_name)
                existing_file_entries.add(src_path)

    def update_states(self):
        running_mols = self.get_slurm_running_jobs()
        for mol, info in self.jobs_state.items():
            work_dir = WORK_DIR / mol
            if mol in self.skip_names and info["status"] not in {"RUNNING", "COMPLETED"}:
                self.jobs_state[mol]["status"] = "SKIPPED"
                continue
            
            if (work_dir / "energy_Density.log").exists():
                self.jobs_state[mol]["status"] = "COMPLETED"
                continue
            if mol in running_mols:
                self.jobs_state[mol]["status"] = "RUNNING"
                continue
            if (work_dir / f"run_md_{mol}.sh").exists():
                if info["status"] == "RUNNING":
                    self.jobs_state[mol]["status"] = "FAILED"
                elif info["status"] != "FAILED":
                    self.jobs_state[mol]["status"] = "PREPARED"

    def display_dashboard(self):
        counts = {"PENDING": 0, "PREPARED": 0, "RUNNING": 0, "COMPLETED": 0, "FAILED": 0, "SKIPPED": 0}
        for info in self.jobs_state.values(): counts[info["status"]] += 1
        logger.info(
            f"--- Queue Status: PENDING:{counts['PENDING']} | RUNNING:{counts['RUNNING']} | "
            f"COMPLETED:{counts['COMPLETED']} | FAILED:{counts['FAILED']} | SKIPPED:{counts['SKIPPED']} ---"
        )
        return counts

    def run_pipeline(self):
        logger.info(">>> Starting Automated MD Pipeline...")
        while True:
            self.scan_inputs()
            self.update_states()
            counts = self.display_dashboard()
            running_count = counts["RUNNING"]
            
            if counts["PENDING"] == 0 and counts["PREPARED"] == 0 and counts["RUNNING"] == 0:
                logger.info(">>> All tasks processed. Extracting final data...")
                self.aggregate_results()
                break

            for mol, info in self.jobs_state.items():
                if info["status"] == "PENDING":
                    work_dir = WORK_DIR / mol
                    work_dir.mkdir(exist_ok=True)
                    
                    logger.info(f"[{mol}] Processing structure...")
                    input_file = info["file"]
                    if "smiles" in info:
                        smiles_file = work_dir / f"{mol}.smi"
                        with open(smiles_file, "w", encoding="utf-8") as sf:
                            sf.write(f"{info['smiles']} {mol}\n")
                        input_file = smiles_file

                    pdb_path, mw = MoleculeParser.prepare_pdb(input_file, mol, work_dir)
                    if pdb_path is None or mw <= 0:
                        self.jobs_state[mol]["status"] = "FAILED"
                        continue
                        
                    try:
                        MDBuilder.generate_mdp(work_dir)
                        MDBuilder.prepare_system(mol, pdb_path, mw, work_dir)
                        MDBuilder.create_slurm_script(mol, work_dir)
                        self.jobs_state[mol]["status"] = "PREPARED"

                        # Submit immediately after preparation when slots are available.
                        if running_count < MAX_CONCURRENT_JOBS:
                            script = work_dir / f"run_md_{mol}.sh"
                            try:
                                subprocess.run(
                                    ["sbatch", script.name],
                                    cwd=work_dir,
                                    stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL,
                                    check=True,
                                )
                                self.jobs_state[mol]["status"] = "RUNNING"
                                logger.info(f"[{mol}] Job submitted to SLURM.")
                                running_count += 1
                            except Exception as e:
                                logger.error(f"[{mol}] Failed to submit job: {e}")
                    except Exception as e:
                        logger.error(f"[{mol}] System preparation failed: {e}")
                        self.jobs_state[mol]["status"] = "FAILED"

            # Backfill previously prepared jobs if queue slots are still available.
            for mol, info in self.jobs_state.items():
                if running_count >= MAX_CONCURRENT_JOBS: break
                if info["status"] == "PREPARED":
                    work_dir = WORK_DIR / mol
                    script = work_dir / f"run_md_{mol}.sh"
                    try:
                        subprocess.run(
                            ["sbatch", script.name],
                            cwd=work_dir,
                            stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            check=True,
                        )
                        self.jobs_state[mol]["status"] = "RUNNING"
                        logger.info(f"[{mol}] Job submitted to SLURM.")
                        running_count += 1
                    except Exception as e:
                        logger.error(f"[{mol}] Failed to submit job: {e}")
            
            self.aggregate_results()
            time.sleep(60)

    def aggregate_results(self):
        all_data =[]
        for mol, info in self.jobs_state.items():
            if info["status"] == "COMPLETED":
                work_dir = WORK_DIR / mol
                res = ResultExtractor.parse_extracted_logs(work_dir, mol)
                ResultExtractor.write_molecule_summary_csv(work_dir, res)
                all_data.append(res)
                
        if all_data:
            df = pd.DataFrame(all_data)
            df = df.sort_values(by=["Molecule"])
            df.to_csv(self.master_csv, index=False)

    def reanalyze_all(self, begin_ps: int = 2000, sample_dt_ps: int = 20):
        logger.info(">>> Starting post-analysis for existing trajectories...")
        all_data = []
        for work_dir in sorted([d for d in WORK_DIR.iterdir() if d.is_dir()]):
            mol = work_dir.name
            extras = PropertyAnalyzer.analyze_work_dir(
                work_dir,
                begin_ps=begin_ps,
                sample_dt_ps=sample_dt_ps,
            )
            res = ResultExtractor.parse_extracted_logs(work_dir, mol)
            for prop, (mean_val, err_val, unit_val) in extras.items():
                res[f"{prop}_Mean"] = mean_val
                res[f"{prop}_Err"] = err_val
                res[f"{prop}_Unit"] = unit_val
            has_any = any(
                res.get(f"{p}_Mean") is not None
                for p in ResultExtractor.PROPERTIES
            ) or res.get("SelfDiffusion_Mean") is not None
            if has_any:
                ResultExtractor.write_molecule_summary_csv(work_dir, res)
                all_data.append(res)

        if all_data:
            df = pd.DataFrame(all_data)
            df = df.sort_values(by=["Molecule"])
            df.to_csv(self.master_csv, index=False)
            logger.info(f">>> Post-analysis completed. Wrote {self.master_csv}")
        else:
            logger.warning(">>> Post-analysis finished, but no analyzable work directories were found.")
