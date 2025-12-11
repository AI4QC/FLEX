"""
CLI wrapper for Crossref-based DOI discovery.

Run from the LLM_RAG_V2 directory:
    python scripts/doi_discovery_crossref.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

from src.doi_discovery import main_crossref  # type: ignore  # noqa: E402


if __name__ == "__main__":
    main_crossref()
