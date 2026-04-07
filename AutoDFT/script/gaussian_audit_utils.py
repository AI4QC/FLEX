import glob
import os
import re
from collections import Counter
from typing import Dict, List

import pandas as pd

from slurm_submit_utils import get_queue_job_names


ERROR_PATTERNS = [
    ("failed_multiplicity", re.compile(r"combination of multiplicity", re.IGNORECASE)),
    ("failed_basis_set", re.compile(r"Atomic number out of range", re.IGNORECASE)),
    ("failed_link_error", re.compile(r"Error termination via Lnk1e", re.IGNORECASE)),
    ("failed_scf", re.compile(r"SCF Done|Convergence failure|SCF has not converged", re.IGNORECASE)),
]


def read_log_tail(log_path: str, max_bytes: int = 20000) -> str:
    if not os.path.exists(log_path):
        return ""

    with open(log_path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        seek_size = min(size, max_bytes)
        f.seek(-seek_size, os.SEEK_END)
        return f.read().decode("utf-8", errors="ignore")


def classify_gaussian_log(log_path: str) -> str:
    if not os.path.exists(log_path):
        return "no_log"

    content = read_log_tail(log_path)
    if "Normal termination" in content:
        return "completed"

    for label, pattern in ERROR_PATTERNS:
        if pattern.search(content):
            return label

    if content.strip():
        return "unknown_failed"
    return "empty_log"


def audit_gaussian_stage(
    input_dir: str,
    log_dir: str,
    job_prefix: str,
    output_dir: str,
) -> Dict[str, str]:
    os.makedirs(output_dir, exist_ok=True)

    gjf_files = sorted(glob.glob(os.path.join(input_dir, "*.gjf")))
    queue_job_names = set()
    try:
        queue_job_names = get_queue_job_names(os.getenv("USER") or "")
    except Exception:
        queue_job_names = set()

    records: List[Dict[str, object]] = []
    for gjf_path in gjf_files:
        mol_id = os.path.splitext(os.path.basename(gjf_path))[0]
        log_path = os.path.join(log_dir, f"{mol_id}.log")
        job_name = f"{job_prefix}_{mol_id}"

        status = classify_gaussian_log(log_path)
        in_queue = job_name in queue_job_names

        if status == "no_log":
            status = "running_or_queued" if in_queue else "not_started"
        elif status in {"failed_multiplicity", "failed_basis_set", "failed_link_error", "failed_scf", "unknown_failed", "empty_log"}:
            if in_queue:
                status = "running_or_queued"

        records.append({
            "molecule_id": mol_id,
            "gjf_path": gjf_path,
            "log_path": log_path if os.path.exists(log_path) else None,
            "job_name": job_name,
            "in_queue": in_queue,
            "status": status,
        })

    df = pd.DataFrame(records)
    summary_counter = Counter(df["status"]) if not df.empty else Counter()
    summary_df = pd.DataFrame(
        [{"status": key, "count": value} for key, value in sorted(summary_counter.items())]
    )

    full_csv = os.path.join(output_dir, "audit_status_full.csv")
    summary_csv = os.path.join(output_dir, "audit_status_summary.csv")
    retry_csv = os.path.join(output_dir, "audit_retry_candidates.csv")

    df.to_csv(full_csv, index=False)
    summary_df.to_csv(summary_csv, index=False)

    retry_statuses = {"not_started", "failed_link_error", "failed_scf", "unknown_failed", "empty_log"}
    retry_df = df[df["status"].isin(retry_statuses)].copy()
    retry_df.to_csv(retry_csv, index=False)

    for status_name in [
        "failed_multiplicity",
        "failed_basis_set",
        "failed_link_error",
        "failed_scf",
        "unknown_failed",
        "running_or_queued",
        "not_started",
    ]:
        status_df = df[df["status"] == status_name].copy()
        if not status_df.empty:
            status_df.to_csv(os.path.join(output_dir, f"{status_name}.csv"), index=False)

    return {
        "full_csv": full_csv,
        "summary_csv": summary_csv,
        "retry_csv": retry_csv,
    }
