import os

from gaussian_audit_utils import audit_gaussian_stage


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

INPUT_DIR = os.path.join(PROJECT_ROOT, "data_out", "step3_gaussian_inputs", "opt_freq")
LOG_DIR = os.path.join(INPUT_DIR, "logs")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "data_out", "step3_audit")
JOB_PREFIX = "autodft_opt"


def main():
    outputs = audit_gaussian_stage(
        input_dir=INPUT_DIR,
        log_dir=LOG_DIR,
        job_prefix=JOB_PREFIX,
        output_dir=OUTPUT_DIR,
    )
    print(f"Saved full audit table to: {outputs['full_csv']}")
    print(f"Saved audit summary to: {outputs['summary_csv']}")
    print(f"Saved retry candidates to: {outputs['retry_csv']}")


if __name__ == "__main__":
    main()
