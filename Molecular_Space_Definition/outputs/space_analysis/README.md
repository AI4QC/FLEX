# Molecular Space Analysis Outputs

## Available spaces

1. `current_822_light/` - lightweight 822-molecule seed-space review package without `.npy` matrices.
2. `current_822/` - full local 822-molecule runtime space with ECFP, SMILES Transformer, and pretrained GROVER.
3. `stage_01_expanded_2822/` to `stage_10_expanded_24327/` - canonical cumulative staged spaces.
4. `stage_10_expanded_24327/` - final 24,327-molecule space for manuscript-level cluster analysis.

Use `current_822` or the latest canonical staged space for downstream generation.

Large `.npy` feature and similarity matrices are intentionally local-only. The review-facing assets are CSV, JSON, Markdown, and figure files.
