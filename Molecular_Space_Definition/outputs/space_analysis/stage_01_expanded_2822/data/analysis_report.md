# Molecular Space Analysis Report

## Dataset
- Input records: 2822
- Analysis records: 2822
- Skipped: {"empty_smiles": 0, "parse_error": 0, "charged": 0, "multifragment": 0}

## Method Summary
- ecfp: dim=2048, projection=umap, cluster=hdbscan_refined, clusters=12, noise=74, notes=cluster_space:umap_10d_nn15;cluster_metric:euclidean;min_cluster_size:40;min_samples:10;reassigned_border_points:0;candidate_score:0.659;family_purity:0.612;role_purity:0.398;family_nmi:0.343
- smiles_transformer: dim=0, projection=not_run, cluster=not_run, clusters=0, noise=0, notes=SMILES Transformer analysis was skipped because no usable backend was available: [Errno 2] No such file or directory: 'H:\\Work\\RA_Work\\Electrolyte_ML_Project-feature-chemical-space-expansion\\Electrolyte_ML_Project-feature-chemical-space-expansion\\Molecular_Space_Definition\\outputs\\space_analysis_runs\\stage_01_expanded_2822_raw\\smiles_transformer\\smiles_transformer_projection.csv'
- gnn: dim=936, projection=umap, cluster=hdbscan_refined, clusters=165, noise=182, notes=local_mpnn:deterministic_untrained_message_passing;cluster_space:umap_10d_nn10;cluster_metric:euclidean;min_cluster_size:8;min_samples:1;reassigned_border_points:0;candidate_score:0.621;family_purity:0.878;role_purity:0.495;family_nmi:0.425

## Cross-Space Comparison
- ecfp vs gnn: mean overlap=0.232, ARI=0.051061132462268295

## Expansion Regions
- bridge: 1361
- exploratory: 855
- conservative: 606
