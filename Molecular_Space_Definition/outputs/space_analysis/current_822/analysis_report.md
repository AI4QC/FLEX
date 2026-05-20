# Molecular Space Analysis Report

## Dataset
- Input records: 822
- Analysis records: 822
- Skipped: {"empty_smiles": 0, "parse_error": 0, "charged": 0, "multifragment": 0}

## Method Summary
- ecfp: dim=2048, projection=umap, cluster=hdbscan_refined, clusters=10, noise=47, notes=cluster_space:umap_10d_nn10;cluster_metric:euclidean;min_cluster_size:25;min_samples:5;reassigned_border_points:0;candidate_score:0.631;family_purity:0.590;role_purity:0.441;family_nmi:0.284
- smiles_transformer: dim=1024, projection=umap, cluster=hdbscan_refined, clusters=10, noise=39, notes=smiles_transformer:device:cpu;weights:trfm_12_23000.pkl;cluster_space:umap_10d_nn30;cluster_metric:euclidean;min_cluster_size:40;min_samples:10;reassigned_border_points:0;candidate_score:0.672;family_purity:0.605;role_purity:0.471;family_nmi:0.351
- gnn: dim=1600, projection=umap, cluster=hdbscan_refined, clusters=10, noise=45, notes=grover_base:huggingmolecules_pretrained;device:cpu;cluster_space:umap_10d_nn10;cluster_metric:euclidean;min_cluster_size:20;min_samples:8;reassigned_border_points:0;candidate_score:0.612;family_purity:0.484;role_purity:0.445;family_nmi:0.197

## Cross-Space Comparison
- ecfp vs gnn: mean overlap=0.228, ARI=0.4895360286968781
- ecfp vs smiles_transformer: mean overlap=0.174, ARI=0.45381604112141255
- gnn vs smiles_transformer: mean overlap=0.169, ARI=0.3961655179451603

## Expansion Regions
- bridge: 336
- exploratory: 303
- conservative: 183
