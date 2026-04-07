# Molecular Space Analysis Report

## Dataset
- Input records: 718
- Analysis records: 680
- Skipped: {"empty_smiles": 0, "parse_error": 0, "charged": 38, "multifragment": 0}

## Method Summary
- ecfp: dim=2048, projection=umap, cluster=hdbscan_refined, clusters=5, noise=4, notes=cluster_space:umap_10d;cluster_metric:euclidean;min_cluster_size:12;min_samples:3;reassigned_border_points:0;candidate_score:0.617;family_purity:0.438;role_purity:0.516
- smiles_lm: dim=384, projection=umap, cluster=hdbscan_refined, clusters=4, noise=0, notes=inference_device:cuda;pooling:cls;cluster_space:umap_10d;cluster_metric:euclidean;min_cluster_size:30;min_samples:8;reassigned_border_points:0;candidate_score:0.648;family_purity:0.466;role_purity:0.487
- smiles_transformer: dim=1024, projection=umap, cluster=hdbscan_refined, clusters=10, noise=84, notes=smiles_transformer:device:cuda;weights:trfm_12_23000.pkl;cluster_space:umap_10d;cluster_metric:euclidean;min_cluster_size:25;min_samples:5;reassigned_border_points:0;candidate_score:0.641;family_purity:0.534;role_purity:0.527
- gnn: dim=1600, projection=umap, cluster=hdbscan_refined, clusters=11, noise=68, notes=grover_base:huggingmolecules_pretrained;device:cuda;cluster_space:umap_10d;cluster_metric:euclidean;min_cluster_size:15;min_samples:3;reassigned_border_points:0;candidate_score:0.605;family_purity:0.480;role_purity:0.515

## Cross-Space Comparison
- ecfp vs gnn: mean overlap=0.247, ARI=0.13719816859448222
- ecfp vs smiles_lm: mean overlap=0.228, ARI=0.027523436325343948
- ecfp vs smiles_transformer: mean overlap=0.167, ARI=0.11727519546558907
- gnn vs smiles_lm: mean overlap=0.195, ARI=0.031660870698632035
- gnn vs smiles_transformer: mean overlap=0.168, ARI=0.3537617773894245
- smiles_lm vs smiles_transformer: mean overlap=0.192, ARI=0.034148793244466714

## Expansion Regions
- bridge: 327
- conservative: 189
- exploratory: 164
