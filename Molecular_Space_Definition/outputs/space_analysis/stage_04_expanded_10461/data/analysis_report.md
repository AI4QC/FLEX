# Molecular Space Analysis Report

## Dataset
- Input records: 10461
- Analysis records: 10461
- Skipped: {"empty_smiles": 0, "parse_error": 0, "charged": 0, "multifragment": 0}

## Method Summary
- ecfp: dim=2048, projection=umap, cluster=hdbscan_refined, clusters=12, noise=652, notes=cluster_space:umap_10d_nn50;cluster_metric:euclidean;min_cluster_size:160;min_samples:30;reassigned_border_points:0;candidate_score:0.627;family_purity:0.572;role_purity:0.475;family_nmi:0.260
- smiles_transformer: dim=1024, projection=umap, cluster=hdbscan_refined, clusters=14, noise=389, notes=smiles_transformer:device:cpu;weights:trfm_12_23000.pkl;cluster_space:umap_10d_nn10;cluster_metric:euclidean;min_cluster_size:160;min_samples:30;reassigned_border_points:0;candidate_score:0.627;family_purity:0.638;role_purity:0.488;family_nmi:0.341
- gnn: dim=936, projection=umap, cluster=hdbscan_refined, clusters=27, noise=398, notes=local_mpnn:deterministic_untrained_message_passing;cluster_space:umap_10d_nn30;cluster_metric:euclidean;min_cluster_size:160;min_samples:30;reassigned_border_points:0;candidate_score:0.590;family_purity:0.720;role_purity:0.495;family_nmi:0.378

## Cross-Space Comparison
- ecfp vs gnn: mean overlap=0.195, ARI=0.1764548913031864
- ecfp vs smiles_transformer: mean overlap=0.062, ARI=0.31250784681830523
- gnn vs smiles_transformer: mean overlap=0.094, ARI=0.3703140262953297

## Expansion Regions
- bridge: 5993
- exploratory: 3095
- conservative: 1373
