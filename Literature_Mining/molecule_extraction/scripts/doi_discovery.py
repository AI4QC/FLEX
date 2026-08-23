"""
CLI wrapper for DOI discovery via OpenAlex.

Run from the molecule-extraction directory:
    python scripts/doi_discovery.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

from src.doi_discovery import main_openalex  # type: ignore  # noqa: E402


if __name__ == "__main__":
    main_openalex()
