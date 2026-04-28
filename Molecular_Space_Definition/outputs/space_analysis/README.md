# Space Analysis Outputs

This folder is the final cleaned result layout for reading the molecular-space analysis.

Recommended reading order:

1. `selected_best_methods/`
   - The main folder for reading results.
   - Contains the best method from each representation family:
     `ECFP`, `SMILES Transformer`, and `GROVER`.
   - Also contains the easiest-to-find score summary under `data/quality_assessment/`.
2. `ECFP/`
   - All maintained fingerprint-space results.
3. `Smiles_LLM/`
   - All maintained SMILES-sequence-space results.
4. `GNN/`
   - All maintained graph-space results.

Current reading of the methods:

- `ECFP`
  - Stable structural baseline.
- `ChemBERTa(cls)`
  - Coarse but very stable semantic SMILES space.
- `SMILES Transformer`
  - Best fine-grained overall chemistry partition after cluster refinement.
- `GROVER`
  - Best graph-based partition after cluster refinement.
- `MHG-GED`
  - Useful coarse graph comparison with stronger basin structure but lower resolution.

Where the scores are:

- `selected_best_methods/data/quality_assessment/method_quality_summary.csv`
  - compact method-level score table
- `selected_best_methods/data/quality_assessment/README.md`
  - explanation of score meanings
