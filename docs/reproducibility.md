# Reproducibility

## Screening protocol

- Target: `long_life_li_metal_battery_additive`.
- Candidate cards: 21,131 generated molecules with complete SP/ESP labels.
- Fixed split: 212 parts, comprising 211 parts of 100 molecules and one of 31.
- Shuffle seed: `20260615`.
- Prompt arms: P0-P4; the second-round comparison uses P1-P4.
- Common sampling: `temperature=0.5`, `top_p=1`.
- Response selection: candidate-ID, copied-SMILES, schema and candidate-count validation.

Exact model IDs and provider-specific thinking settings are stored in
`LLM_Virtual_Screening/configs/model_registry_multikey_split.json` and the
campaign manifests. The P5 campaign settings are in
`LLM_Virtual_Screening/results/third_round/model_settings.json`.
P5 has accepted responses for all 1,060 model/batch combinations.

## Paper numerical analysis

From the repository root with Python >=3.11:

```bash
python LLM_Virtual_Screening/scripts/rebuild_public_analysis.py --out analysis-output
```

This standard-library command checks source bindings and writes seven tables
covering model support, tested DFT, MD summaries, tested-additive support,
prospective redox coordinates and set memberships, and paired scores.
The [paper reproduction map](paper_reproduction.md) lists the input files.
[Source Data instructions](source_data.md) cover workbook building, saved-file
verification and external trace downloads.

## Data access

Git contains the curated screening, committee, experimental and validation
tables, the four Source Data workbooks and their manifests. Large accepted
records are in the [HF dataset](https://huggingface.co/datasets/AI4QC/FLEX-Literature),
with object/member mappings in [hf_release_manifest.csv](hf_release_manifest.csv).
The experimental `hf_manifest.csv` supplies revision-specific trace URLs and
SHA-256 hashes. The dataset is private and requires access. Original
experimental software files are retained by the authors and available on request.

## Module checks

Install each module's declared dependencies before running its checks:

```bash
python -m unittest Molecular_Space_Generation.tests.test_generation_pipeline
python -m unittest discover -s LLM_Virtual_Screening/tests -p "test_*.py"
```
