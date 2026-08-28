"""Build the graph twice and fail if the bytes differ.

The artifact is derived and not committed, so every number quoted from it - in a
README, in a PR description, in a paper - rests on the build being reproducible.
If it stops being, those numbers quietly stop meaning anything, and nothing else
would notice.

    python Knowledge_Graph/scripts/check_deterministic.py
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "Knowledge_Graph" / "scripts" / "build_graph.py"
ARTIFACT = ROOT / "Knowledge_Graph" / "outputs" / "concept_property_graph.json"


def build() -> str:
    subprocess.run([sys.executable, str(BUILD)], check=True, capture_output=True)
    return hashlib.sha256(ARTIFACT.read_bytes()).hexdigest()


def main() -> int:
    first = build()
    second = build()
    if first != second:
        print(f"::error::the graph build is not deterministic: {first} != {second}")
        return 1
    print(f"deterministic: {first}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
