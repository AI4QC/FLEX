"""
CLI wrapper for DOI discovery via OpenAlex.

Run from the repository root:
    python Literature_Mining/molecule_extraction/scripts/doi_discovery.py
"""

from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


from Literature_Mining.molecule_extraction.src.doi_discovery import main_openalex  # noqa: E402


if __name__ == "__main__":
    main_openalex()
