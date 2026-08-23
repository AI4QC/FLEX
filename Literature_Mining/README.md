# Literature Mining

This stage provides two related but distinct inputs to the electrolyte
discovery workflow:

- `molecule_extraction/`: literature discovery, full-text extraction, molecule
  normalization, and the final fluorinated-electrolyte seed library.
- `insight_mining/`: LLM-assisted extraction of electrolyte design insights and
  machine-learning method summaries used to inform downstream analysis and
  screening Prompts.

The subdirectories retain their existing entry points and result layouts to
avoid a deep refactor before the FLEX repository format is finalized.
