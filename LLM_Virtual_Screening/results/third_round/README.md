# P5 screening and P4-to-P5 analysis

Paper P5 is the frozen internal prompt `li_metal_additive_v009_p6`. The public
prompt is a JSON object at `../../prompts/li_metal_additive_v009_p6.json`.
It is not JSONL. Scientific values and candidate identities in accepted tables
are preserved. Primary Top 20, secondary Top 20 and Top 200 are separate lists.
The rankings contain 2,400 candidate/member/list records. The availability table
contains 190 annotations recorded during the campaign; it is historical evidence,
not a current stock or price guarantee, and was not supplied as model-facing data.

`tested_scores.csv` contains 45 tested molecule/member pairs. Blank scores and
paired changes mean no accepted score record, never zero. `rankings/model_support.csv`
counts distinct members actually present for each version/list/candidate. A zero
observed shortlist count does not turn a missing raw score into a measured zero.
`composition/composition.csv` preserves the accepted populations: tested identities
were excluded after selection, without replacement. Missing descriptors retain the
original denominators and missingness.

`rationale_references.csv` projects 2,008 original audit records to reference flags,
matched field paths and counts, and source selection SHA256. Original model text,
excerpts and raw replies are excluded. This does not reclassify reference evidence.
`F6_evidence_pairs.csv` and `F6_heatmap.csv` are accepted numerical manuscript inputs;
correlations remain descriptive and retrospective.

`accepted_campaign.csv` binds all 1,060 accepted model/batch selections to their
request, receipt, prompt, schema and configuration hashes. `batch_sources.csv`
binds the 212 frozen candidate batches. All source batch and accepted selection
hashes were verified. Every accepted prompt/schema/batch list agrees with the
campaign inputs. All 1,060 accepted configuration hashes match the frozen config.
`model_settings.json` is an allowlisted scientific settings projection. The
returned model aliases are observable receipt values, not proof of an undisclosed
backend build. For Gemini the model is encoded by the request route, so the
requested model is taken from the matching frozen configuration and the absent
request model field is marked explicitly. No endpoints, credentials or billing
records are included.

Rebuild summaries and plot inputs offline from the repository root:

```console
python LLM_Virtual_Screening/scripts/rebuild_public_analysis.py --out analysis-output
```

The command verifies published input hashes, checks all four frozen closeout plot
input tables, and writes seven rebuilt CSVs plus a check report. It uses Python's
standard library and makes no model, network, Gaussian or GROMACS calls.
Source and destination hashes are in `../../data/validation/curation_manifest.json`;
package file hashes are in `manifest.json`.
