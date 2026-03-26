# Molecular Space Analysis Report

## Dataset
- Input records: 718
- Analysis records: 680
- Skipped: {"empty_smiles": 0, "parse_error": 0, "charged": 38, "multifragment": 0}

## Method Summary
- ecfp: dim=2048, projection=umap, cluster=hdbscan, clusters=5, noise=164, notes=
- smiles_lm: dim=384, projection=umap, cluster=hdbscan, clusters=3, noise=182, notes=inference_device:cuda;pooling:cls
- smiles_transformer: dim=1024, projection=umap, cluster=hdbscan, clusters=8, noise=309, notes=smiles_transformer:device:cuda;weights:trfm_12_23000.pkl
- gnn: dim=1600, projection=umap, cluster=hdbscan, clusters=2, noise=36, notes=grover_base:huggingmolecules_pretrained;device:cuda

## Cross-Space Comparison
- ecfp vs gnn: mean overlap=0.247, ARI=0.32666825721345744
- ecfp vs smiles_lm: mean overlap=0.228, ARI=0.46006536847363416
- ecfp vs smiles_transformer: mean overlap=0.167, ARI=0.10896061732869058
- gnn vs smiles_lm: mean overlap=0.195, ARI=0.44980866643367934
- gnn vs smiles_transformer: mean overlap=0.168, ARI=0.03745601652090617
- smiles_lm vs smiles_transformer: mean overlap=0.192, ARI=0.0799335636885984

## Expansion Regions
- bridge: 280
- exploratory: 213
- conservative: 187
