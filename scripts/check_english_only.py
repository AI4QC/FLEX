"""
Fail if Chinese appears outside the places that keep it on purpose.

The repository is English. A one-time sweep decays: the next report generator
lands with a Chinese heading, or someone "finishes the translation" by deleting a
string that a feature depends on. So the rule is checked rather than remembered,
and every exception carries its reason here.

Usage (from repository root):

    python scripts/check_english_only.py
    python scripts/check_english_only.py --list   # show every hit, allowed or not
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

# CJK ideographs, CJK punctuation, and full-width forms. Not a general non-ASCII
# check: chemistry prose legitimately carries alpha, beta, primes, en dashes and
# superscripts, and flagging those would train people to ignore this script.
CJK = re.compile(r"[　-〿一-鿿＀-￯]")

# Paths that may contain Chinese, each with the reason it is not a bug.
ALLOWED: dict[str, str] = {
    "README.zh-CN.md":
        "the Chinese translation of README.md, linked from it",

    "docs/zh-CN/README.md":
        "index of existing Chinese supplementary reports and methodology notes",
    "docs/zh-CN/molecular_generation.md":
        "Chinese supplementary methodology note; the maintained workflow is English",
    "docs/zh-CN/molecular_space_analysis.md":
        "Chinese supplementary methodology note; the maintained workflow is English",
    "docs/zh-CN/electrolyte_insight_report.md":
        "existing Chinese supplementary insight report; generators emit English only",
    "docs/zh-CN/molecular_space_822_three_method_report.md":
        "one Chinese supplementary copy of the 822-molecule representation report",
    "docs/zh-CN/feedback_pilot/README.md":
        "existing Chinese supplementary Qwen feedback-pilot report",

    "LLM_Virtual_Screening/scripts/run_prompt_sweep.py":
        "matches the billing errors Chinese LLM providers return; translating "
        "them classifies a spent quota as an unknown failure",
    "LLM_Virtual_Screening/tests/test_multimodel_payloads.py":
        "asserts on the provider billing strings, on MicuAPI's own Chinese "
        "placeholder key, and on the zh output of the bilingual review packet",
    "LLM_Virtual_Screening/scripts/build_model_benchmark_review_packet.py":
        "emits blind_packet_visual.html and blind_packet_visual_zh.html; the "
        "Chinese is one of two supported output languages",
    "LLM_Virtual_Screening/scripts/build_second_round_review_html.py":
        "builds the bilingual review form; its Chinese half pairs with English "
        "in the committed artifact",

    "LLM_Virtual_Screening/results/second_round/expert_review/README.md":
        "parallel bilingual, for a panel that reads Chinese",
    "LLM_Virtual_Screening/results/second_round/expert_review/"
    "second_round_expert_review.html":
        "the review form the panel actually used; bilingual, and manifest-covered",

    "LLM_Virtual_Screening/results/first_round/expert_review/scores/reviewer5.csv":
        "one reviewer's own comments, preserved as written; English is in "
        "comment_translations.csv",
    "LLM_Virtual_Screening/results/first_round/expert_review/webapp/"
    "first_round_scores.csv":
        "the same comments, aggregated by the import script",
    "LLM_Virtual_Screening/results/first_round/expert_review/"
    "comment_translations.csv":
        "holds the original wording beside the English gloss, by design",
    "LLM_Virtual_Screening/results/first_round/expert_review/README.md":
        "quotes the ambiguous original it declines to resolve",

    "Literature_Mining/insight_mining/results/electrolyte/processed/"
    "electrolyte_insight_records_cleaned.jsonl":
        "one full-width comma inside extracted literature evidence, carried "
        "through from the source paper; extraction data, not prose",

    "README.md":
        "the language switcher names the other language in its own script",
    "scripts/check_english_only.py":
        "this file, which has to name them",
}


def tracked_text_files(root: Path, include_untracked: bool = False) -> list[Path]:
    command = ["git", "ls-files", "-z"]
    if include_untracked:
        command += ["--cached", "--others", "--exclude-standard"]
    out = subprocess.run(
        command, cwd=root, capture_output=True, check=True
    ).stdout
    files = []
    for raw in out.split(b"\0"):
        if not raw:
            continue
        path = root / raw.decode()
        if path.name.lower() == "api.txt":
            continue
        try:
            head = path.read_bytes()[:8000]
        except OSError:
            continue
        if b"\x00" in head:  # binary
            continue
        files.append(path)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true",
                        help="print every file with Chinese, allowed or not")
    parser.add_argument("--include-untracked", action="store_true",
                        help="also check non-ignored files before staging")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    offenders: list[tuple[str, int]] = []
    allowed_seen: set[str] = set()

    for path in tracked_text_files(root, args.include_untracked):
        rel = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        hits = CJK.findall(text)
        if not hits:
            continue
        if rel in ALLOWED:
            allowed_seen.add(rel)
            if args.list:
                print(f"  allowed  {len(hits):5d}  {rel}")
            continue
        offenders.append((rel, len(hits)))

    stale = sorted(set(ALLOWED) - allowed_seen)
    if stale:
        print("Allowlist entries that no longer contain Chinese - drop them, or "
              "the list stops describing the repository:")
        for rel in stale:
            print(f"  {rel}")

    if offenders:
        print("\nChinese outside the allowlist:")
        for rel, n in sorted(offenders, key=lambda item: -item[1]):
            print(f"  {n:5d}  {rel}")
        print("\nEither translate it, or add it to ALLOWED in this file with the "
              "reason it has to stay.")
        return 1

    print(f"English only: {len(allowed_seen)} allowlisted files carry Chinese "
          "on purpose, nothing else does.")
    return 0 if not stale else 1


if __name__ == "__main__":
    sys.exit(main())
