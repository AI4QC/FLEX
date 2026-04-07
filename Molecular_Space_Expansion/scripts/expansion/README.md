# Expansion Code

This folder contains the maintained molecular expansion pipeline.

Main files:

- `expansion_pipeline.py`
  - Main driver for seed loading, LLM expansion, deduplication, rule filtering, and commercial checks.
- `llm_expansion.py`
  - LLM prompting and candidate parsing.
- `chemistry_utils.py`
  - Canonicalization, descriptors, family labels, and chemistry rule filters.
- `commercial_check.py`
  - PubChem-based commercial availability checks.
- `expansion_config.py`
  - Default configuration and path setup.
- `expansion_io.py`
  - Input/output helpers.
