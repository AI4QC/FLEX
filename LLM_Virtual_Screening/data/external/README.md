# External Computation Inputs

AutoDFT and AutoMD implementations are maintained outside this repository.
Candidate-pool reconstruction accepts their exported tables as optional local
inputs:

- `autodft_database_clean.csv`
- `automd_master_results.csv`

These files are ignored by Git. Supply alternative paths with
`build_candidate_pool.py --autodft-csv ... --automd-csv ...` when needed.
Historical candidate-pool manifests retain their original source paths as
provenance records; those paths are not current repository dependencies.
