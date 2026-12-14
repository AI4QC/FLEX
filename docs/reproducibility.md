# Reproducibility

## Frozen screening protocol

- Target: `long_life_li_metal_battery_additive`
- Candidate cards: 21,131 generated, complete-SP/ESP molecules
- Split: 212 fixed parts (211 x 100 plus one x 31)
- Shuffle seed: `20260615`
- Feedback comparison: FP-Positive case only, FP-Cases only, FP-No hypotheses,
  and Feedback prompt. The paired control is the Matched no-feedback prompt.
  The Pilot prompt is the historical baseline.
- Common sampling where configurable: `temperature=0.5`, `top_p=1`
- Acceptance authority: strict local candidate-ID, copied-SMILES, schema, and
  candidate-count validation

The [model registry](../LLM_Virtual_Screening/configs/model_registry.json)
records the published model identities and sampling settings. Campaign records
preserve the settings used in each run. See the [screening guide](../LLM_Virtual_Screening/README.md)
for separate endpoint configuration and endpoint-specific limits on replication.

## Offline checks

```bash
python -m unittest Molecular_Space_Generation.tests.test_generation_pipeline
python -m unittest discover -s LLM_Virtual_Screening/tests -p "test_*.py"
```

Screening across the four feedback conditions and the later five-model
Mechanism-guided prompt campaign are complete. The Mechanism-guided prompt
campaign accepted all 1,060 model/batch combinations. Raw responses remain
outside Git. Committee, Mechanism-guided screening, experimental and validation
tables carry source hashes and per-package manifests. The paper-to-file map is in
[paper_reproduction.md](paper_reproduction.md). The
[naming map](../data/naming_map.csv) links published names to the original
identifiers used in frozen manifests. The offline export command
is `python LLM_Virtual_Screening/scripts/rebuild_public_analysis.py --help`.
It does not call a model or launch a calculation.

The [remote archive inventory](hf_release_manifest.csv) identifies archived
records and frozen inputs. The [Source Data index](source_data.md) includes the
[Fig. 5 archive](../data/paper/SourceData_Figure5.zip) and the four [supporting datasets](../data/paper/). The [SI map](paper_reproduction.md#supplementary-figures) covers Figs. S1–S39 and Tables S1–S35.
