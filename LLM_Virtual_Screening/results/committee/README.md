# Retrospective committee assessment

`blind/` preserves the accepted A2 categorical, ordinal, cell-level and prespecified
descriptor-baseline tables. A2_scores.json contains the structured scoring result,
not raw model replies. Five anonymous model member IDs and a committee summary
are distinct from human reviewer1-reviewer5 identities.

`evidence/rules.json` contains the chair's eight consolidated endpoint-specific
rules, hypotheses, unresolved points, aggregate votes and dispositions of 31
candidate rules. Initial/discussion response bodies and verbatim quoted comments
are excluded. Keep, modify or delete votes do not establish empirical truth.
Retained exploratory associations are not validated prospective classifiers.
Candidate Rule-8 and consolidated R8 belong to different numbering systems;
consult the explicit decision and rule text. `audit_summary.json` preserves the
source audit counts, including five nonblocking failed checks; it does not claim
that every audit check passed. `lessons_mapping.csv` maps retained and restricted
lessons to the final prompt. `feedback_records.json` preserves measured endpoints,
missingness, concentration aggregation and limitations. `P5.schema.json` is the
frozen output schema; its historical title mentions P4, while the enforced
prompt_version is internal P6. Neither title nor schema bytes were rewritten.

The single frozen P5 prompt is `../../prompts/li_metal_additive_v009_p6.json`.
`../../prompts/committee/bindings.json` documents the actual A2/B2/C1 request
versions. Full original responses and operational audits are outside this public
Git package. No committee rerun or new assessment was performed.
