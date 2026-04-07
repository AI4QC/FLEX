import os

from slurm_submit_utils import submit_gaussian_batch


MAX_QUEUE_SIZE = 90
CHECK_INTERVAL = 60

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

INPUT_DIR = os.path.join(PROJECT_ROOT, "data_out", "step3_gaussian_inputs", "opt_freq")
LOG_DIR = os.path.join(INPUT_DIR, "logs")
SLURM_SCRIPT = os.path.join(SCRIPT_DIR, "slurm-g16.sh")
JOB_PREFIX = "autodft_opt"


def main():
    submit_gaussian_batch(
        input_dir=INPUT_DIR,
        log_dir=LOG_DIR,
        slurm_script=SLURM_SCRIPT,
        job_prefix=JOB_PREFIX,
        max_queue_size=MAX_QUEUE_SIZE,
        check_interval=CHECK_INTERVAL,
    )


if __name__ == "__main__":
    main()
