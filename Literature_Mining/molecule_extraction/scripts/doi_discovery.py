"""
CLI wrapper for DOI discovery via OpenAlex.

Run from the repository root:
    python Literature_Mining/molecule_extraction/scripts/doi_discovery.py
"""

from __future__ import annotations


from Literature_Mining.molecule_extraction.src.doi_discovery import main_openalex


if __name__ == "__main__":
    main_openalex()
