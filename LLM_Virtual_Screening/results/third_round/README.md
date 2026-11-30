# P5 screening and P4-to-P5 analysis

The P5 prompt is the JSON object at
`../../prompts/li_metal_additive_v009_p6.json`. Primary Top 20, secondary Top 20
and Top 200 are separate lists. `rankings/rankings.csv` contains 2,400
candidate/member/list records. `availability.csv` contains 190 supplier and
catalogue annotations recorded during the campaign. These annotations describe
supplier evidence at the recorded dates and were compiled separately from
model-facing data.

`tested_scores.csv` contains 45 tested molecule/member pairs. Blank scores and
paired changes indicate missing score records. `rankings/model_support.csv`
counts distinct members for each version/list/candidate. Shortlist counts and
available raw scores are distinct quantities. `composition/composition.csv`
summarizes the selected populations after excluding tested identities without
replacement; descriptor denominators and missingness are explicit.

`rationale_references.csv` contains reference flags, matched field paths, counts
and source selection SHA256 for 2,008 candidate/endpoint records.
`F6_evidence_pairs.csv` and `F6_heatmap.csv` contain numerical manuscript inputs
and descriptive retrospective correlations.

`accepted_campaign.csv` links 1,060 accepted model/batch selections to request,
receipt, prompt, schema and configuration hashes. `batch_sources.csv` identifies
212 candidate batches. `model_settings.json` describes requested model and
sampling settings. `accepted_campaign.csv` separately records returned model
aliases. For Gemini, the requested model is identified by the request route
and configuration; request-field availability is explicit.

Rebuild summaries and plot inputs offline from the repository root:

```console
python LLM_Virtual_Screening/scripts/rebuild_public_analysis.py --out analysis-output
```

The command uses Python's standard library and public input tables. It writes
seven rebuilt CSVs and a check report. Source hashes are recorded in
`../../data/validation/curation_manifest.json`; package file hashes are recorded
in `manifest.json`.
