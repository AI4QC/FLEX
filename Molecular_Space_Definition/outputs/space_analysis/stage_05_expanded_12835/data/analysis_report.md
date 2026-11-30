# Molecular Space Analysis Report

## Dataset
- Input records: 12835
- Analysis records: 12835
- Skipped: {"empty_smiles": 0, "parse_error": 0, "charged": 0, "multifragment": 0}

## Method Summary
- ecfp: dim=2048, projection=umap, cluster=hdbscan_refined, clusters=10, noise=281, notes=cluster_space:umap_10d_nn50;cluster_metric:euclidean;min_cluster_size:125;min_samples:25;reassigned_border_points:0;candidate_score:0.606;family_purity:0.535;role_purity:0.474;family_nmi:0.227
- smiles_transformer: dim=1024, projection=umap, cluster=hdbscan_refined, clusters=14, noise=365, notes=smiles_transformer:device:cpu;weights:trfm_12_23000.pkl;cluster_space:umap_10d_nn15;cluster_metric:euclidean;min_cluster_size:160;min_samples:30;reassigned_border_points:0;candidate_score:0.606;family_purity:0.565;role_purity:0.456;family_nmi:0.297
- gnn: dim=936, projection=umap, cluster=hdbscan_refined, clusters=29, noise=792, notes=local_mpnn:deterministic_untrained_message_passing;cluster_space:umap_10d_nn50;cluster_metric:euclidean;min_cluster_size:160;min_samples:30;reassigned_border_points:0;candidate_score:0.590;family_purity:0.725;role_purity:0.497;family_nmi:0.374

## Cross-Space Comparison
- ecfp vs gnn: mean overlap=0.192, ARI=0.14729767132759572
- ecfp vs smiles_transformer: mean overlap=0.058, ARI=0.2913989081720244
- gnn vs smiles_transformer: mean overlap=0.089, ARI=0.26159957014681406

## Expansion Regions
- bridge: 7536
- exploratory: 3692
- conservative: 1607
