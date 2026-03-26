# Molecular Space Expansion

Chemical space definition and molecule expansion for fluorinated liquid-electrolyte discovery.

This module is organized around a simple workflow: first define a chemically meaningful molecular space, then use that map to guide downstream expansion. The current emphasis is the first step, with side-by-side evaluation of fingerprint, sequence-model, and graph-based representations.

## Highlights

- Compares `ECFP`, `ChemBERTa`, `SMILES Transformer`, and pretrained graph backends on the same fluorinated-electrolyte set.
- Separates `space definition` from `molecule expansion`, so representation quality is evaluated before generation.
- Publishes curated outputs with figures, cluster notes, and compact data summaries under [`outputs/space_analysis/`](outputs/space_analysis/).
- Retains two conclusions at once:
  - `SMILES Transformer` is the strongest high-purity sequence-model control.
  - `GNN + MHG-GED` is the most usable final global map for expansion planning.

## Project Status

Primary curated outputs:

- [`outputs/space_analysis/main_result/`](outputs/space_analysis/main_result/)
  - Main four-representation analysis.
  - Final operational cluster map: `gnn_mhg_ged`.
- [`outputs/space_analysis/comparison_graph/`](outputs/space_analysis/comparison_graph/)
  - Same non-graph branches.
  - Graph comparison branch: `gnn_grover`.
- [`outputs/space_analysis/README.md`](outputs/space_analysis/README.md)
  - Entry point for all organized result folders.

## Best Representation Snapshots

### 1. ECFP Baseline

![ECFP projection](outputs/space_analysis/main_result/figures/ecfp_projection.png)

`ECFP` is the structural baseline. It mainly captures local substructure overlap, so it is best interpreted as a conservative chemistry-neighborhood map rather than a semantic or functional representation.

In this dataset it forms a broad ether-rich basin with smaller carbonate, aromatic, and sulfone neighborhoods. That makes it useful as a baseline control, but not ideal as the main space definition.

Cluster interpretation:

- [`outputs/space_analysis/ECFP/morgan_radius2_2048bits/cluster_notes.md`](outputs/space_analysis/ECFP/morgan_radius2_2048bits/cluster_notes.md)

### 2. Best Sequence Model: SMILES Transformer

![SMILES Transformer projection](outputs/space_analysis/main_result/figures/smiles_transformer_pretrained_projection.png)

`SMILES Transformer` gives the strongest sequence-model result in the current comparison. It isolates narrow and chemically coherent islands for highly fluorinated ethers, esters/carbonates, sulfones, phosphate-like additives, and aromatic fluorinated motifs.

Its limitation is global usability: the clusters are pure, but the overall map is too fragmented and leaves a large fraction of molecules as noise. For that reason it is kept as the best sequence-model control rather than the final expansion map.

Cluster interpretation:

- [`outputs/space_analysis/Smiles_LLM/smiles_transformer_pretrained/cluster_notes.md`](outputs/space_analysis/Smiles_LLM/smiles_transformer_pretrained/cluster_notes.md)

### 3. Final Selected Map: GNN + MHG-GED

![MHG-GED projection](outputs/space_analysis/main_result/figures/gnn_mhg_ged_projection.png)

`GNN + MHG-GED` is the final selected representation for downstream expansion planning. It gives a more balanced medium-granularity partition of the space, separating fluorinated cyclic carbonates, perfluoroaromatics, bridge motifs, bulky aromatic additives, and the major fluorinated-ether solvent region in a way that remains chemically interpretable across the full map.

Although its heuristic score is below `SMILES Transformer`, it is the stronger operational choice because the cluster-to-cluster relationships are more stable and more usable for deciding where expansion should occur.

Cluster interpretation:

- [`outputs/space_analysis/GNN/pretrained_mhg_ged_graph/cluster_notes.md`](outputs/space_analysis/GNN/pretrained_mhg_ged_graph/cluster_notes.md)

## Why The Final Result Uses GNN + MHG-GED

The project distinguishes between `best local purity` and `best global usability`.

- `SMILES Transformer` is better at finding narrow, high-purity chemistry islands.
- `GNN + MHG-GED` is better at defining one practical global map that can guide expansion strategy.

That is why the repository keeps both conclusions, but uses `GNN + MHG-GED` as the main result.

## Repository Layout

```text
Molecular_Space_Expansion/
|- scripts/
|  |- analysis/        # Molecular-space analysis workflows
|  `- expansion/       # Molecule expansion workflows
|- outputs/            # Curated results, working outputs, archive
|- models/             # Local model snapshots and weights (ignored in git)
|- third_party/        # Downloaded upstream source snapshots (ignored in git)
|- run_space_analysis.py
|- run_expansion.py
`- README.md
```

## Quick Start

Download local model assets:

```bash
python Molecular_Space_Expansion/scripts/analysis/download_model_assets.py --assets all
```

Run the space analysis:

```bash
python Molecular_Space_Expansion/run_space_analysis.py \
  --methods ecfp smiles_lm smiles_transformer gnn \
  --smiles-model Molecular_Space_Expansion/models/chemberta/DeepChem_ChemBERTa-77M-MTR \
  --offline-models \
  --smiles-pooling cls \
  --graph-model mhg_ged \
  --use-umap \
  --use-hdbscan \
  --log-level INFO
```

Rebuild the curated output layout:

```bash
python Molecular_Space_Expansion/scripts/analysis/publish_space_analysis_outputs.py --force
```

Run molecule expansion:

```bash
python Molecular_Space_Expansion/run_expansion.py \
  --seed-jsonl LLM_RAG_V3/results/clean_data_result/fluorinated_electrolytes_clean.jsonl \
  --data-dir Molecular_Space_Expansion/data \
  --max-new 5000
```

## GitHub Upload Policy

`models/` and `third_party/` are local runtime dependencies, not the primary scientific deliverables of this repository.

- `models/` stores downloaded checkpoints, tokenizer files, and local caches.
- `third_party/` stores upstream source snapshots used by local adapters.

For a standard GitHub repository, these directories are usually **not** committed. The repository should primarily keep:

- source code
- curated markdown reports
- small figures referenced by the README
- lightweight CSV or JSON summaries when useful

The large assets can be reconstructed locally through:

- [`scripts/analysis/download_model_assets.py`](scripts/analysis/download_model_assets.py)

Supporting notes:

- [`models/README.md`](models/README.md)
- [`third_party/README.md`](third_party/README.md)

## Will The README Images Still Render On GitHub?

Yes, as long as two conditions are satisfied:

- the image paths remain repository-relative
- the corresponding image files are committed to the repository

The current README uses relative paths such as:

- [`outputs/space_analysis/main_result/figures/`](outputs/space_analysis/main_result/figures/)

So after upload to GitHub, the figures will still render normally if those `.png` files are included in the repo. They only disappear when the image files themselves are not uploaded.

## Environment

- Python `3.10` is the current tested environment.
- Install `rdkit` with Conda, then install `requirements.txt`.
- Validated test command:

```bash
conda run -n ai4electrolyte python -m unittest Molecular_Space_Expansion.tests.test_space_analysis
```
