# Molecular Space Analysis Report

## Dataset
- Input records: 718
- Analysis records: 680
- Skipped: {"empty_smiles": 0, "parse_error": 0, "charged": 38, "multifragment": 0}

## Method Summary
- ecfp: dim=2048, projection=umap, cluster=hdbscan, clusters=5, noise=164, notes=
- smiles_lm: dim=384, projection=umap, cluster=hdbscan, clusters=3, noise=182, notes=inference_device:cuda;pooling:cls

## Cross-Space Comparison
- ecfp vs smiles_lm: mean overlap=0.228, ARI=0.46006536847363416

## Expansion Regions
- exploratory: 262
- bridge: 237
- conservative: 181
