"""
CLI wrapper for DOI discovery.

Usage (from repository root):

    python LLM_RAG_V2/scripts/doi_discovery.py

This will update data/doi_list_seed.csv by querying Crossref for
fluorinated-electrolyte-related keywords.
"""

import os
import sys


SCRIPT_DIR = os.path.dirname(__file__)
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.doi_discovery import main  # type: ignore  # noqa: E402


if __name__ == "__main__":
    main()

