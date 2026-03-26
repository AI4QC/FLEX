# Molecular Space Analysis Report

## Dataset
- Input records: 718
- Analysis records: 680
- Skipped: {"empty_smiles": 0, "parse_error": 0, "charged": 38, "multifragment": 0}

## Method Summary
- ecfp: dim=2048, projection=umap, cluster=hdbscan, clusters=5, noise=164, notes=
- smiles_lm: dim=384, projection=umap, cluster=hdbscan, clusters=5, noise=424, notes=inference_device:cuda;pooling:mean

## Cross-Space Comparison
- ecfp vs smiles_lm: mean overlap=0.187, ARI=0.08060402494674766

## Expansion Regions
- exploratory: 444
- bridge: 137
- conservative: 99
