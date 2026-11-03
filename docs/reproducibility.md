# Reproducibility

## Frozen screening protocol

- Target: `long_life_li_metal_battery_additive`
- Candidate cards: 21,131 generated, complete-SP/ESP molecules
- Split: 212 fixed parts (211 x 100 plus one x 31)
- Shuffle seed: `20260615`
- Prompt arms: P0-P4; the active second-round comparison uses P1-P4
- Common sampling: `temperature=0.5`, `top_p=1`
- Acceptance authority: strict local candidate-ID, copied-SMILES, schema, and
  candidate-count validation

Provider-specific thinking settings and exact model IDs are stored in
`LLM_Virtual_Screening/configs/model_registry_multikey_split.json` and campaign
manifests. Secrets are read from ignored local files or environment variables.

## Offline checks

```bash
python -m unittest Molecular_Space_Generation.tests.test_generation_pipeline
python -m unittest discover -s LLM_Virtual_Screening/tests -p "test_*.py"
```

The P1-P4 campaign and the later five-model P5 campaign are complete. P5
accepted all 1,060 model/batch combinations; raw responses remain outside Git.
Public committee, third-round, experimental and validation tables carry source
hashes and per-package manifests. The paper-to-file map is in
[paper_reproduction.md](paper_reproduction.md). The new offline export command
is `python LLM_Virtual_Screening/scripts/rebuild_public_analysis.py --help`.
It does not call a model or launch a calculation.

The HF list contains only accepted records and frozen batch inputs; it is a
proposed publication inventory, not a completed data deposit. Review and commit
of this branch are still pending. F5 remains a manuscript placeholder.
