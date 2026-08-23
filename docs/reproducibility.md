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

```powershell
python -m unittest Molecular_Space_Generation.tests.test_generation_pipeline
python -m unittest discover -s LLM_Virtual_Screening/tests -p "test_*.py"
```

The current campaign is explicitly marked in progress. Final accepted JSONL,
coverage summaries, usage/cost tables, and SHA256 manifests will be published
only after strict-valid recovery closes.
