# Retrospective committee assessment

`blind/` contains A2 categorical, ordinal, cell-level and prespecified
descriptor-baseline tables. `A2_scores.json` contains structured scoring results.
Five anonymous model member IDs and the committee summary identify model
assessments; reviewer1-reviewer5 identify human reviewers.

`evidence/rules.json` contains eight consolidated endpoint-specific rules,
hypotheses, unresolved scientific questions, aggregate votes and dispositions
of 31 candidate rules. Candidate Rule-8 and consolidated R8 use separate
numbering systems; the decision and rule text identify their meanings.
`lessons_mapping.csv` maps rules and exploratory associations to the final
prompt. `feedback_records.json` contains measured endpoints, concentration
aggregation, missingness and sampling limitations. `P5.schema.json` defines
the structured output format.

The P5 prompt is `../../prompts/li_metal_additive_v009_p6.json`.
`../../prompts/committee/bindings.json` identifies the A2/B2/C1 request versions.
Original responses are distributed in the accompanying evidence dataset.
