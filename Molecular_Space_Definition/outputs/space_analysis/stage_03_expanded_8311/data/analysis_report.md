# Molecular Space Analysis Report

## Dataset
- Input records: 8311
- Analysis records: 8311
- Skipped: {"empty_smiles": 0, "parse_error": 0, "charged": 0, "multifragment": 0}

## Method Summary
- ecfp: dim=2048, projection=umap, cluster=hdbscan_refined, clusters=11, noise=253, notes=cluster_space:umap_10d_nn10;cluster_metric:euclidean;min_cluster_size:100;min_samples:20;reassigned_border_points:0;candidate_score:0.632;family_purity:0.614;role_purity:0.486;family_nmi:0.294
- smiles_transformer: dim=1024, projection=umap, cluster=hdbscan_refined, clusters=12, noise=744, notes=smiles_transformer:device:cpu;weights:trfm_12_23000.pkl;cluster_space:umap_10d_nn50;cluster_metric:euclidean;min_cluster_size:100;min_samples:20;reassigned_border_points:0;candidate_score:0.587;family_purity:0.485;role_purity:0.468;family_nmi:0.190
- gnn: dim=936, projection=umap, cluster=hdbscan_refined, clusters=26, noise=385, notes=local_mpnn:deterministic_untrained_message_passing;cluster_space:umap_10d_nn50;cluster_metric:euclidean;min_cluster_size:125;min_samples:25;reassigned_border_points:0;candidate_score:0.600;family_purity:0.747;role_purity:0.496;family_nmi:0.418

## Cross-Space Comparison
- ecfp vs gnn: mean overlap=0.195, ARI=0.17926277362476517
- ecfp vs smiles_transformer: mean overlap=0.052, ARI=0.7780790142873414
- gnn vs smiles_transformer: mean overlap=0.072, ARI=0.12461791647065038

## Expansion Regions
- bridge: 4881
- exploratory: 2562
- conservative: 868
