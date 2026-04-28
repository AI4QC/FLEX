import json
import os
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from config import (
    FAILED_REPORT_FILE,
    INPUT_DIR,
    MAX_CONCURRENT_JOBS,
    OUTPUT_DIR,
    PIPELINE_STATE_FILE,
    SKIP_LIST_FILE,
    WORK_DIR,
    logger,
)
from md_builder import MDBuilder
from mol_parser import MoleculeParser
from property_analyzer import PropertyAnalyzer
from result_extractor import ResultExtractor


class PipelineManager:
    JOB_STATE_FILE = "job_state.txt"

    def __init__(self, poll_interval: int = 60, retry_failed: bool = False):
        self.poll_interval = max(5, int(poll_interval))
        self.retry_failed = retry_failed
        self.jobs_state = {}
        self.master_csv = OUTPUT_DIR / "Master_Results.csv"
        self.skip_names = set()
        self.load_state()

    @staticmethod
    def _now() -> str:
        return datetime.now().astimezone().isoformat(timespec="seconds")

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
            atom_lines = lines[2 : 2 + natoms]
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
    def _infer_xyz_metadata(cls, xyz_path: Path) -> tuple[str, str]:
        stem = cls._sanitize_name(xyz_path.stem)
        structure_tag = ""
        try:
            with open(xyz_path, "r", encoding="utf-8") as f:
                _ = f.readline()
                comment = f.readline().strip()
        except Exception:
            comment = ""

        formula = cls._build_formula_from_xyz(xyz_path)
        if formula:
            structure_tag = cls._sanitize_name(formula)
        elif comment:
            try:
                float(comment.replace("D", "E"))
            except ValueError:
                structure_tag = cls._sanitize_name(comment)

        if structure_tag and structure_tag.lower() != stem.lower():
            return f"{stem}_{structure_tag}", structure_tag
        return stem, structure_tag

    def _normalize_job_info(self, mol: str, info: dict) -> dict:
        normalized = dict(info)
        file_path = normalized.get("file")
        if isinstance(file_path, str):
            normalized["file"] = Path(file_path)
        normalized["status"] = normalized.get("status", "PENDING")
        normalized["created_at"] = normalized.get("created_at", self._now())
        normalized["last_updated"] = normalized.get("last_updated", normalized["created_at"])
        if normalized.get("file"):
            normalized["source_file"] = normalized.get("source_file", normalized["file"].name)
            normalized["source_stem"] = normalized.get(
                "source_stem",
                self._sanitize_name(normalized["file"].stem),
            )
        normalized["structure_tag"] = normalized.get("structure_tag", "")
        normalized["molecule"] = mol
        return normalized

    def load_state(self):
        if not PIPELINE_STATE_FILE.exists():
            return
        try:
            data = json.loads(PIPELINE_STATE_FILE.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning(f"Failed to load pipeline state file {PIPELINE_STATE_FILE}: {exc}")
            return

        jobs = data.get("jobs", {})
        for mol, info in jobs.items():
            self.jobs_state[mol] = self._normalize_job_info(mol, info)
        if self.jobs_state:
            logger.info(f"Loaded persisted pipeline state for {len(self.jobs_state)} molecules.")

    def save_state(self):
        payload = {
            "saved_at": self._now(),
            "retry_failed": self.retry_failed,
            "poll_interval": self.poll_interval,
            "jobs": {},
        }
        for mol, info in sorted(self.jobs_state.items()):
            serializable = dict(info)
            if isinstance(serializable.get("file"), Path):
                serializable["file"] = str(serializable["file"].resolve())
            payload["jobs"][mol] = serializable
        PIPELINE_STATE_FILE.write_text(
            json.dumps(payload, indent=2, sort_keys=True),
            encoding="utf-8",
        )

    def _set_status(
        self,
        mol: str,
        status: str,
        reason: Optional[str] = None,
        stage: Optional[str] = None,
        job_id: Optional[str] = None,
    ):
        info = self.jobs_state[mol]
        info["status"] = status
        info["last_updated"] = self._now()
        if stage:
            info["stage"] = stage
        if job_id:
            info["slurm_job_id"] = job_id
        if reason is not None:
            info["message"] = reason
        if status == "FAILED":
            info["failure_reason"] = reason or info.get("failure_reason", "Unknown failure")
        elif status in {"PENDING", "PREPARED", "RUNNING", "COMPLETED"}:
            info.pop("failure_reason", None)

    @classmethod
    def _job_state_path(cls, work_dir: Path) -> Path:
        return work_dir / cls.JOB_STATE_FILE

    @classmethod
    def _read_job_state(cls, work_dir: Path) -> dict:
        state_file = cls._job_state_path(work_dir)
        state = {}
        if not state_file.exists():
            return state
        try:
            with open(state_file, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if "=" not in line:
                        continue
                    key, value = line.rstrip("\n").split("=", 1)
                    state[key.strip()] = value.strip()
        except Exception:
            return {}
        return state

    @staticmethod
    def _is_job_complete(work_dir: Path) -> bool:
        return all((work_dir / f"energy_{prop}.log").exists() for prop in ResultExtractor.PROPERTIES)

    @staticmethod
    def _is_system_prepared(work_dir: Path) -> bool:
        required = [
            work_dir / "em.mdp",
            work_dir / "nvt.mdp",
            work_dir / "md.mdp",
            work_dir / "box.gro",
            work_dir / "system.top",
        ]
        script_ready = any(work_dir.glob("run_md_*.sh"))
        return script_ready and all(path.exists() for path in required)

    def get_slurm_running_jobs(self):
        try:
            user = os.environ.get("USER") or os.environ.get("USERNAME") or "root"
            res = subprocess.run(
                ["squeue", "-u", user, "--format=%j|%i", "--noheader"],
                capture_output=True,
                text=True,
                check=True,
            )
        except Exception:
            return {}

        jobs = {}
        for line in res.stdout.splitlines():
            line = line.strip()
            if not line or "|" not in line:
                continue
            job_name, job_id = line.split("|", 1)
            if not job_name.startswith("gmx_"):
                continue
            jobs[job_name.replace("gmx_", "", 1)] = job_id.strip()
        return jobs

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
        input_files = sorted([p for p in INPUT_DIR.glob("*.*") if p.is_file()])
        used_names = set(self.jobs_state.keys())
        existing_smi_entries = set()
        existing_file_entries = set()

        for mol, info in self.jobs_state.items():
            src_file = info.get("file")
            if not src_file:
                continue
            src_path = str(Path(src_file).resolve())
            if "source_line" in info:
                existing_smi_entries.add((src_path, info["source_line"]))
            else:
                existing_file_entries.add(src_path)
            self.jobs_state[mol] = self._normalize_job_info(mol, info)

        for f in input_files:
            suffix = f.suffix.lower()
            if suffix not in [".smi", ".mol", ".mol2", ".pdb", ".xyz"]:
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
                    self.jobs_state[unique_name] = {
                        "molecule": unique_name,
                        "file": f.resolve(),
                        "source_file": f.name,
                        "source_stem": self._sanitize_name(f.stem),
                        "structure_tag": "",
                        "status": "SKIPPED" if unique_name in self.skip_names else "PENDING",
                        "smiles": smiles,
                        "source_line": idx,
                        "created_at": self._now(),
                        "last_updated": self._now(),
                    }
                    used_names.add(unique_name)
                    existing_smi_entries.add(smi_key)
                continue

            src_path = str(f.resolve())
            if src_path in existing_file_entries:
                continue

            structure_tag = ""
            if suffix == ".xyz":
                mol_name, structure_tag = self._infer_xyz_metadata(f)
            else:
                mol_name = self._sanitize_name(f.stem)
            unique_name = mol_name
            n = 2
            while unique_name in used_names:
                unique_name = f"{mol_name}_{n}"
                n += 1
            self.jobs_state[unique_name] = {
                "molecule": unique_name,
                "file": f.resolve(),
                "source_file": f.name,
                "source_stem": self._sanitize_name(f.stem),
                "structure_tag": structure_tag,
                "status": "SKIPPED" if unique_name in self.skip_names else "PENDING",
                "created_at": self._now(),
                "last_updated": self._now(),
            }
            used_names.add(unique_name)
            existing_file_entries.add(src_path)

    def update_states(self):
        running_mols = self.get_slurm_running_jobs()
        for mol, info in sorted(self.jobs_state.items()):
            work_dir = WORK_DIR / mol
            job_state = self._read_job_state(work_dir)
            job_status = job_state.get("status")
            job_stage = job_state.get("stage")
            job_message = job_state.get("message")
            job_id = job_state.get("job_id")

            if job_stage:
                info["stage"] = job_stage
            if job_message:
                info["message"] = job_message
            if job_id:
                info["slurm_job_id"] = job_id

            if mol in self.skip_names and info["status"] not in {"RUNNING", "COMPLETED"}:
                self._set_status(mol, "SKIPPED", reason="Listed in skip_molecules.txt", stage=job_stage, job_id=job_id)
                continue

            if info["status"] == "SKIPPED" and mol not in self.skip_names:
                next_status = "PREPARED" if self._is_system_prepared(work_dir) else "PENDING"
                self._set_status(mol, next_status, stage=job_stage, job_id=job_id)

            if self._is_job_complete(work_dir) or job_status == "COMPLETED":
                self._set_status(mol, "COMPLETED", reason=job_message, stage=job_stage, job_id=job_id)
                continue

            if mol in running_mols:
                self._set_status(mol, "RUNNING", reason=job_message, stage=job_stage, job_id=running_mols[mol])
                continue

            if info["status"] == "FAILED" and self.retry_failed:
                next_status = "PREPARED" if self._is_system_prepared(work_dir) else "PENDING"
                self._set_status(mol, next_status, reason="Retry requested by user", stage=job_stage, job_id=job_id)
                continue

            if job_status == "FAILED":
                if self.retry_failed:
                    next_status = "PREPARED" if self._is_system_prepared(work_dir) else "PENDING"
                    self._set_status(mol, next_status, reason="Retry requested by user", stage=job_stage, job_id=job_id)
                else:
                    self._set_status(mol, "FAILED", reason=job_message or "Job script failed", stage=job_stage, job_id=job_id)
                continue

            if job_status in {"INTERRUPTED", "RUNNING", "SUBMITTED"} and self._is_system_prepared(work_dir):
                self._set_status(mol, "PREPARED", reason=job_message or "Ready for resume", stage=job_stage, job_id=job_id)
                continue

            if self._is_system_prepared(work_dir):
                if info["status"] not in {"FAILED", "SKIPPED"} or self.retry_failed:
                    self._set_status(mol, "PREPARED", reason=job_message, stage=job_stage, job_id=job_id)
                continue

            if info["status"] not in {"FAILED", "SKIPPED"}:
                self._set_status(mol, "PENDING", reason=job_message, stage=job_stage, job_id=job_id)

    @staticmethod
    def _format_progress_bar(done: int, total: int, width: int = 28) -> str:
        if total <= 0:
            return "[" + "-" * width + "]"
        filled = min(width, int(round(width * done / total)))
        return "[" + "#" * filled + "-" * (width - filled) + "]"

    def display_dashboard(self):
        counts = {key: 0 for key in ["PENDING", "PREPARED", "RUNNING", "COMPLETED", "FAILED", "SKIPPED"]}
        for info in self.jobs_state.values():
            counts[info["status"]] += 1

        total = sum(counts.values())
        done = counts["COMPLETED"] + counts["FAILED"] + counts["SKIPPED"]
        bar = self._format_progress_bar(done, total)
        logger.info(
            f"Progress {bar} {done}/{total} | "
            f"PENDING:{counts['PENDING']} PREPARED:{counts['PREPARED']} RUNNING:{counts['RUNNING']} "
            f"COMPLETED:{counts['COMPLETED']} FAILED:{counts['FAILED']} SKIPPED:{counts['SKIPPED']}"
        )

        failed_names = sorted([mol for mol, info in self.jobs_state.items() if info["status"] == "FAILED"])
        if failed_names:
            preview = ", ".join(failed_names[:5])
            suffix = "" if len(failed_names) <= 5 else f" ... (+{len(failed_names) - 5} more)"
            logger.warning(f"Failed molecules: {preview}{suffix}")
        return counts

    def _prepare_molecule(self, mol: str, info: dict):
        work_dir = WORK_DIR / mol
        work_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"[{mol}] Preparing input structure and simulation files.")
        input_file = info["file"]
        if "smiles" in info:
            smiles_file = work_dir / f"{mol}.smi"
            with open(smiles_file, "w", encoding="utf-8") as sf:
                sf.write(f"{info['smiles']} {mol}\n")
            input_file = smiles_file

        pdb_path, mw = MoleculeParser.prepare_pdb(input_file, mol, work_dir)
        if pdb_path is None or mw <= 0:
            self._set_status(mol, "FAILED", reason="Structure parsing failed or molecular weight invalid")
            return

        try:
            MDBuilder.generate_mdp(work_dir)
            MDBuilder.prepare_system(mol, pdb_path, mw, work_dir)
            MDBuilder.create_slurm_script(mol, work_dir)
            self._set_status(mol, "PREPARED", reason="System prepared")
        except Exception as exc:
            logger.error(f"[{mol}] System preparation failed: {exc}")
            self._set_status(mol, "FAILED", reason=str(exc))

    @staticmethod
    def _parse_job_id(stdout: str) -> Optional[str]:
        match = re.search(r"Submitted batch job (\d+)", stdout)
        return match.group(1) if match else None

    def _submit_job(self, mol: str, work_dir: Path) -> bool:
        script = work_dir / f"run_md_{mol}.sh"
        if not script.exists():
            self._set_status(mol, "FAILED", reason="SLURM submission script is missing")
            return False
        try:
            res = subprocess.run(
                ["sbatch", script.name],
                cwd=work_dir,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=True,
            )
        except Exception as exc:
            logger.error(f"[{mol}] Failed to submit job: {exc}")
            self._set_status(mol, "FAILED", reason=f"SLURM submission failed: {exc}")
            return False

        job_id = self._parse_job_id(res.stdout or "")
        self._set_status(mol, "RUNNING", reason="Job submitted to SLURM", stage="QUEUE", job_id=job_id)
        if job_id:
            logger.info(f"[{mol}] Job submitted to SLURM with job id {job_id}.")
        else:
            logger.info(f"[{mol}] Job submitted to SLURM.")
        return True

    def _attach_source_metadata(self, res: dict, info: dict):
        res["SourceFile"] = info.get("source_file")
        res["SourceStem"] = info.get("source_stem")
        res["StructureTag"] = info.get("structure_tag")
        res["SourceLine"] = info.get("source_line")

    @staticmethod
    def _merge_extra_properties(res: dict, extras: dict):
        for prop, (mean_val, err_val, unit_val) in extras.items():
            res[f"{prop}_Mean"] = mean_val
            res[f"{prop}_Err"] = err_val
            res[f"{prop}_Unit"] = unit_val

    def aggregate_results(self):
        all_data = []
        for mol, info in sorted(self.jobs_state.items()):
            if info["status"] != "COMPLETED":
                continue
            work_dir = WORK_DIR / mol
            res = ResultExtractor.parse_extracted_logs(work_dir, mol)
            self._attach_source_metadata(res, info)
            self._merge_extra_properties(res, PropertyAnalyzer.collect_existing_analysis(work_dir))
            ResultExtractor.write_molecule_summary_csv(work_dir, res)
            all_data.append(res)

        if all_data:
            df = pd.DataFrame(all_data)
            df = df.sort_values(by=["Molecule"])
            df.to_csv(self.master_csv, index=False)

    def write_failure_report(self):
        failed_rows = []
        for mol, info in sorted(self.jobs_state.items()):
            if info["status"] != "FAILED":
                continue
            failed_rows.append(
                {
                    "Molecule": mol,
                    "Source": str(info.get("file", "")),
                    "SourceFile": info.get("source_file"),
                    "SourceStem": info.get("source_stem"),
                    "StructureTag": info.get("structure_tag"),
                    "Stage": info.get("stage"),
                    "FailureReason": info.get("failure_reason") or info.get("message"),
                    "SLURMJobID": info.get("slurm_job_id"),
                    "LastUpdated": info.get("last_updated"),
                }
            )

        df = pd.DataFrame(
            failed_rows,
            columns=[
                "Molecule",
                "Source",
                "SourceFile",
                "SourceStem",
                "StructureTag",
                "Stage",
                "FailureReason",
                "SLURMJobID",
                "LastUpdated",
            ],
        )
        df.to_csv(FAILED_REPORT_FILE, index=False)

    def run_pipeline(self):
        logger.info(">>> Starting Automated MD Pipeline...")
        logger.info(
            f"State file: {PIPELINE_STATE_FILE} | Failure report: {FAILED_REPORT_FILE} | Poll interval: {self.poll_interval}s"
        )
        if self.retry_failed:
            logger.info("Retry mode enabled: FAILED molecules will be rebuilt or requeued when possible.")

        try:
            while True:
                self.scan_inputs()
                self.update_states()
                counts = self.display_dashboard()
                running_count = counts["RUNNING"]

                if counts["PENDING"] == 0 and counts["PREPARED"] == 0 and counts["RUNNING"] == 0:
                    logger.info(">>> All tasks processed. Extracting final data...")
                    self.aggregate_results()
                    self.write_failure_report()
                    self.save_state()
                    break

                submitted = []
                for mol, info in sorted(self.jobs_state.items()):
                    if info["status"] != "PENDING":
                        continue

                    self._prepare_molecule(mol, info)

                    if self.jobs_state[mol]["status"] == "PREPARED" and running_count < MAX_CONCURRENT_JOBS:
                        work_dir = WORK_DIR / mol
                        if self._submit_job(mol, work_dir):
                            running_count += 1
                            submitted.append(mol)

                self.update_states()
                counts = self.display_dashboard()
                running_count = counts["RUNNING"]
                for mol, info in sorted(self.jobs_state.items()):
                    if running_count >= MAX_CONCURRENT_JOBS:
                        break
                    if info["status"] != "PREPARED":
                        continue
                    work_dir = WORK_DIR / mol
                    if self._submit_job(mol, work_dir):
                        running_count += 1
                        submitted.append(mol)

                if submitted:
                    logger.info(f"Submitted {len(submitted)} job(s) this round: {', '.join(submitted[:8])}")
                else:
                    logger.info("No new jobs submitted in this polling round.")

                self.aggregate_results()
                self.write_failure_report()
                self.save_state()
                time.sleep(self.poll_interval)
        except KeyboardInterrupt:
            logger.warning("Pipeline interrupted by user. Saving current state before exit.")
            self.aggregate_results()
            self.write_failure_report()
            self.save_state()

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
            info = self.jobs_state.get(mol, {})
            self._attach_source_metadata(res, info)
            self._merge_extra_properties(res, extras)
            has_any = any(res.get(f"{p}_Mean") is not None for p in ResultExtractor.PROPERTIES) or res.get("SelfDiffusion_Mean") is not None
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

    def collect_existing_results(self):
        logger.info(">>> Collecting existing per-molecule analysis into Master_Results.csv without rerunning GROMACS...")
        all_data = []
        for work_dir in sorted([d for d in WORK_DIR.iterdir() if d.is_dir()]):
            mol = work_dir.name
            res = ResultExtractor.parse_extracted_logs(work_dir, mol)
            info = self.jobs_state.get(mol, {})
            self._attach_source_metadata(res, info)

            extras = PropertyAnalyzer.collect_existing_analysis(work_dir)
            self._merge_extra_properties(res, extras)

            has_any = any(res.get(f"{p}_Mean") is not None for p in ResultExtractor.PROPERTIES)
            has_extra = any(res.get(f"{p}_Mean") is not None for p in PropertyAnalyzer.EXTRA_PROPS)
            if not (has_any or has_extra):
                continue

            ResultExtractor.write_molecule_summary_csv(work_dir, res)
            all_data.append(res)

        if all_data:
            df = pd.DataFrame(all_data)
            df = df.sort_values(by=["Molecule"])
            df.to_csv(self.master_csv, index=False)
            logger.info(f">>> Existing results collected. Wrote {self.master_csv}")
        else:
            logger.warning(">>> No existing per-molecule results were found to aggregate.")
