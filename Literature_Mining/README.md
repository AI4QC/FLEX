# Literature Mining

This stage provides two related but distinct inputs to the electrolyte
discovery workflow:

- `molecule_extraction/`: literature discovery, full-text extraction, molecule
  normalization, and the final fluorinated-electrolyte seed library.
- `insight_mining/`: LLM-assisted extraction of electrolyte design insights and
  machine-learning method summaries used to inform downstream analysis and
  screening Prompts.

Both subdirectories follow the FLEX repository conventions: `src/` holds
importable library code, `scripts/` holds CLI entry points, and all imports are
absolute from the repository root. Result layouts under `results/` are unchanged
so that existing manifests stay valid. See `docs/repository_conventions.md`.
