import getpass
import glob
import os
import subprocess
import time
from typing import Dict, List, Set


def get_user_name() -> str:
    return os.getenv("USER") or getpass.getuser()


def log_has_normal_termination(log_path: str) -> bool:
    if not os.path.exists(log_path):
        return False

    try:
        with open(log_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            file_size = f.tell()
            seek_size = min(file_size, 4096)
            f.seek(-seek_size, os.SEEK_END)
            tail = f.read().decode("utf-8", errors="ignore")
        return "Normal termination" in tail
    except OSError:
        return False


def get_queue_job_names(user_name: str) -> Set[str]:
    cmd = ["squeue", "-u", user_name, "-h", "-o", "%j"]
    try:
        output = subprocess.check_output(cmd, text=True)
    except subprocess.CalledProcessError:
        return set()
    except FileNotFoundError:
        raise RuntimeError("squeue not found. This scheduler must run on the Slurm cluster.")

    return {line.strip() for line in output.splitlines() if line.strip()}


def get_queue_count(user_name: str) -> int:
    cmd = ["squeue", "-u", user_name, "-h"]
    try:
        output = subprocess.check_output(cmd, text=True)
    except subprocess.CalledProcessError:
        return 9999
    except FileNotFoundError:
        raise RuntimeError("squeue not found. This scheduler must run on the Slurm cluster.")

    return sum(1 for line in output.splitlines() if line.strip())


def submit_gaussian_batch(
    input_dir: str,
    log_dir: str,
    slurm_script: str,
    job_prefix: str,
    max_queue_size: int = 90,
    check_interval: int = 60,
) -> None:
    if not os.path.exists(input_dir):
        raise FileNotFoundError(f"Input directory not found: {input_dir}")
    if not os.path.exists(slurm_script):
        raise FileNotFoundError(f"Slurm script not found: {slurm_script}")

    os.makedirs(log_dir, exist_ok=True)
    gjf_files = sorted(glob.glob(os.path.join(input_dir, "*.gjf")))
    if not gjf_files:
        print(f"No .gjf files found in {input_dir}")
        return

    user_name = get_user_name()
    print(f"--- Slurm Gaussian Feeder ---")
    print(f"User: {user_name}")
    print(f"Input Dir: {input_dir}")
    print(f"Task Count: {len(gjf_files)}")
    print(f"Max Queue Size: {max_queue_size}")
    print(f"Check Interval: {check_interval}s")
    print(f"Slurm Script: {slurm_script}")

    pending_tasks: List[Dict[str, str]] = []
    skipped_completed = 0
    for gjf_path in gjf_files:
        mol_id = os.path.splitext(os.path.basename(gjf_path))[0]
        log_path = os.path.join(log_dir, f"{mol_id}.log")
        if log_has_normal_termination(log_path):
            skipped_completed += 1
            continue

        pending_tasks.append({
            "mol_id": mol_id,
            "gjf_path": gjf_path,
            "job_name": f"{job_prefix}_{mol_id}",
        })

    print(f"Already completed: {skipped_completed}")
    print(f"Pending submission: {len(pending_tasks)}")

    current_index = 0
    while current_index < len(pending_tasks):
        queue_count = get_queue_count(user_name)
        slots_available = max_queue_size - queue_count

        if slots_available <= 0:
            timestamp = time.strftime("%H:%M:%S")
            print(f"[{timestamp}] Queue full ({queue_count}/{max_queue_size}). Waiting {check_interval}s...")
            time.sleep(check_interval)
            continue

        queue_job_names = get_queue_job_names(user_name)
        submitted_this_round = 0

        while current_index < len(pending_tasks) and submitted_this_round < slots_available:
            task = pending_tasks[current_index]
            job_name = task["job_name"]
            gjf_path = task["gjf_path"]
            mol_id = task["mol_id"]

            if job_name in queue_job_names:
                print(f"[{mol_id}] Already queued as {job_name}, skipping re-submit.")
                current_index += 1
                continue

            cmd = [
                "sbatch",
                "--job-name", job_name,
                slurm_script,
                os.path.basename(gjf_path),
            ]
            try:
                output = subprocess.check_output(
                    cmd,
                    cwd=input_dir,
                    text=True,
                    stderr=subprocess.STDOUT,
                ).strip()
                print(f"[{mol_id}] Submitted: {output}")
            except subprocess.CalledProcessError as exc:
                print(f"[{mol_id}] Submit failed: {exc.output.strip()}")
            else:
                submitted_this_round += 1
                queue_job_names.add(job_name)

            current_index += 1

        if current_index < len(pending_tasks):
            time.sleep(2)

    print("All pending Gaussian jobs have been submitted or were already queued.")
