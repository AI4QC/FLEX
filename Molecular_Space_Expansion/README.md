# Molecular Space Expansion

Chemical space definition and molecule expansion for fluorinated liquid-electrolyte discovery.

This module is organized around a simple workflow: first define a chemically meaningful molecular space, then use that map to guide downstream expansion. The current emphasis is the first step, with side-by-side evaluation of fingerprint, sequence-model, and graph-based representations.

## Highlights

- Compares `ECFP`, `ChemBERTa`, `SMILES Transformer`, and pretrained graph backends on the same fluorinated-electrolyte set.
- Separates `space definition` from `molecule expansion`, so representation quality is evaluated before generation.
- Uses refined cluster definition: clustering is performed in a cluster-specific embedding space, while the 2D UMAP figure is used only for visualization.
- Publishes curated outputs with figures, cluster notes, and compact data summaries under [`outputs/space_analysis/`](outputs/space_analysis/).
- Current conclusion:
  - `SMILES Transformer` is the strongest fine-grained overall chemistry map.
  - `GROVER` is the strongest graph-based partition.
  - `ChemBERTa(cls)` is the most stable coarse semantic control.

## Project Status

Primary curated outputs:

- [`outputs/space_analysis/selected_best_methods/`](outputs/space_analysis/selected_best_methods/)
  - Main result folder.
  - Contains the best method from each representation family: `ECFP`, `SMILES Transformer`, and `GROVER`.
- [`outputs/space_analysis/ECFP/`](outputs/space_analysis/ECFP/)
  - All maintained fingerprint-space results.
- [`outputs/space_analysis/Smiles_LLM/`](outputs/space_analysis/Smiles_LLM/)
  - All maintained sequence-model results.
- [`outputs/space_analysis/GNN/`](outputs/space_analysis/GNN/)
  - All maintained graph-space results.
- [`outputs/space_analysis/README.md`](outputs/space_analysis/README.md)
  - Entry point for all organized result folders.
- [`outputs/space_analysis/selected_best_methods/data/quality_assessment/method_quality_summary.csv`](outputs/space_analysis/selected_best_methods/data/quality_assessment/method_quality_summary.csv)
  - Current method-level score table.

## Best Representation Snapshots

### 1. ECFP Baseline

![ECFP projection](outputs/space_analysis/selected_best_methods/figures/ecfp_projection.png)

`ECFP` is the structural baseline. It mainly captures local substructure overlap, so it is best interpreted as a conservative chemistry-neighborhood map rather than a semantic or functional representation.

After cluster refinement it separates aromatic fluorinated motifs, cyclic carbonate or ester motifs, perfluorocyclic structures, and a broad low-complexity solvent basin. That makes it useful as a structural control, but not the main chemistry map.

Cluster interpretation:

- [`outputs/space_analysis/ECFP/morgan_radius2_2048bits/cluster_interpretation_and_expansion.md`](outputs/space_analysis/ECFP/morgan_radius2_2048bits/cluster_interpretation_and_expansion.md)

### 2. Best Sequence Model: SMILES Transformer

![SMILES Transformer projection](outputs/space_analysis/selected_best_methods/figures/smiles_transformer_pretrained_projection.png)

`SMILES Transformer` gives the strongest overall fine-grained result in the current comparison. It isolates chemically coherent islands for aromatic fluorinated ethers, cyclic carbonates, sulfones or imides, phosphate-like additives, compact ester motifs, and multiple ether subfamilies.

The earlier high-noise issue was substantially reduced by refining the cluster definition. It now remains the most resolved representation in the project rather than only a control model.

Cluster interpretation:

- [`outputs/space_analysis/Smiles_LLM/smiles_transformer_pretrained/cluster_interpretation_and_expansion.md`](outputs/space_analysis/Smiles_LLM/smiles_transformer_pretrained/cluster_interpretation_and_expansion.md)

### 3. Best Graph View: GROVER

![GROVER projection](outputs/space_analysis/selected_best_methods/figures/gnn_grover_projection.png)

`GROVER` is the strongest graph-based partition in the current project. After cluster refinement it resolves aromatic additives, cyclic carbonates, perfluoro esters, several ether subfamilies, sulfone or imide motifs, and phosphorus-rich bridge chemistry more clearly than the alternate graph backend.

It is still less fine-grained than `SMILES Transformer`, but it is the best graph-space corroboration of the chemically meaningful regions seen in the sequence-model space.

Cluster interpretation:

- [`outputs/space_analysis/GNN/pretrained_grover_graph/cluster_interpretation_and_expansion.md`](outputs/space_analysis/GNN/pretrained_grover_graph/cluster_interpretation_and_expansion.md)

## How To Read The Final Result

The project now keeps three complementary conclusions:

- `SMILES Transformer`
  - Best fine-grained overall chemistry partition.
- `GROVER`
  - Best graph-based partition.
- `ChemBERTa(cls)`
  - Best coarse low-noise semantic control.

`selected_best_methods/` therefore serves as the main reading folder, while the family folders keep the full per-method comparison context.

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
  --graph-model grover_base \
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

## Environment

- Python `3.10` is the current tested environment.
- Install `rdkit` with Conda, then install `requirements.txt`.
- Validated test command:

```bash
conda run -n ai4electrolyte python -m unittest Molecular_Space_Expansion.tests.test_space_analysis
```
