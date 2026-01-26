import logging
import subprocess

from config import MAX_CONCURRENT_JOBS, USER_NAME


logger = logging.getLogger(__name__)


def run_cmd(cmd: str, cwd: str | None = None, quiet: bool = True) -> None:
    """Run a shell command with optional working directory and logging."""
    stdout = subprocess.DEVNULL if quiet else None
    stderr = subprocess.DEVNULL if quiet else None
    try:
        subprocess.check_call(cmd, shell=True, cwd=cwd, stdout=stdout, stderr=stderr)
    except subprocess.CalledProcessError as exc:
        logger.error("Command failed (cwd=%s): %s", cwd, cmd)
        raise exc


def get_running_jobs_count() -> int:
    """
    Check how many jobs the current user has in Slurm.

    Fails safe by returning MAX_CONCURRENT_JOBS if the command is not available.
    """
    try:
        cmd = f"squeue -u {USER_NAME} -h | wc -l"
        result = subprocess.check_output(cmd, shell=True)
        return int(result.strip())
    except Exception:
        return MAX_CONCURRENT_JOBS

