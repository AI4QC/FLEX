# Molecular Space Definition CLI

Standalone command-line tools. None of these are imported by other code; run them
as files from the repository root.

- `download_model_assets.py`
  - Downloads and stores model assets under `Molecular_Space_Definition/models/`
    and `third_party/`.
- `assess_space_analysis.py`
  - Post hoc quality assessment that does not treat ECFP as ground truth.
  - Computes coverage, silhouette, family purity, role alignment, cluster
    separation, cluster balance, and granularity metrics.
  - Produces the `heuristic_overall_score` table used in the curated outputs.
- `publish_space_analysis_outputs.py`
  - Reorganizes raw run outputs into the curated
    `selected_best_methods / ECFP / Smiles_LLM / GNN / archive` layout.
- `redraw_published_projection_figures.py`
  - Regenerates projection figures for an already-published output directory.
  - Takes no arguments and starts work immediately, overwriting tracked PNGs under
    `outputs/space_analysis/`. It ignores `--help`. Do not run it to inspect it.
