# Molecular Space Analysis Report

## Dataset
- Input records: 718
- Analysis records: 680
- Skipped: {"empty_smiles": 0, "parse_error": 0, "charged": 38, "multifragment": 0}

## Method Summary
- ecfp: dim=2048, projection=umap, cluster=hdbscan, clusters=5, noise=164, notes=
- smiles_lm: dim=384, projection=umap, cluster=hdbscan, clusters=3, noise=182, notes=inference_device:cuda;pooling:cls
- smiles_transformer: dim=1024, projection=umap, cluster=hdbscan, clusters=8, noise=309, notes=smiles_transformer:device:cuda;weights:trfm_12_23000.pkl
- gnn: dim=1024, projection=umap, cluster=hdbscan, clusters=5, noise=226, notes=mhg_ged:pretrained_graph_autoencoder;device:cuda

## Cross-Space Comparison
- ecfp vs gnn: mean overlap=0.332, ARI=0.38717630448845347
- ecfp vs smiles_lm: mean overlap=0.228, ARI=0.46006536847363416
- ecfp vs smiles_transformer: mean overlap=0.167, ARI=0.10896061732869058
- gnn vs smiles_lm: mean overlap=0.244, ARI=0.3454968622908367
- gnn vs smiles_transformer: mean overlap=0.199, ARI=0.08156254965214928
- smiles_lm vs smiles_transformer: mean overlap=0.192, ARI=0.0799335636885984

## Expansion Regions
- exploratory: 271
- bridge: 208
- conservative: 201
