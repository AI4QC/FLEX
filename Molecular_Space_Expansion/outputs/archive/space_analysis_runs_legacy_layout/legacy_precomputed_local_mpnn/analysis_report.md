# Molecular Space Analysis Report

## Dataset
- Input records: 718
- Analysis records: 680
- Skipped: {"empty_smiles": 0, "parse_error": 0, "charged": 38, "multifragment": 0}

## Method Summary
- ecfp: dim=2048, projection=umap, cluster=hdbscan, clusters=5, noise=164, notes=
- smiles_lm: dim=384, projection=umap, cluster=hdbscan, clusters=5, noise=424, notes=loaded_precomputed:smiles_lm_features.npy
- gnn: dim=936, projection=umap, cluster=hdbscan, clusters=9, noise=151, notes=local_mpnn:deterministic_untrained_message_passing

## Cross-Space Comparison
- ecfp vs gnn: mean overlap=0.257, ARI=0.23259368370191882
- ecfp vs smiles_lm: mean overlap=0.187, ARI=0.08060402494674766
- gnn vs smiles_lm: mean overlap=0.223, ARI=0.08889626632071165

## Expansion Regions
- exploratory: 460
- conservative: 147
- bridge: 73
