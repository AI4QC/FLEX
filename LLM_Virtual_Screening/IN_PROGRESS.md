# Screening Campaign Status: In Progress

The second-round P1-P4 multi-model campaign is still undergoing strict-valid
failed-batch recovery. The source code, Prompt variants, schemas, fixed
21,131-card/212-part protocol, and accepted outputs produced so far are retained,
but the final five-model accepted composites and comparative summaries are not
yet frozen.

Current publication boundary:

- Runtime requests, raw responses, validations, retry artifacts, logs, and API
  credentials remain local and ignored.
- Strict-valid successes are frozen and never rerun.
- Only validator-proven SMILES-copy errors may be repaired mechanically with a
  hash receipt; all other unresolved batches require the original model and
  Prompt settings.
- Final consolidated JSONL, summary tables, usage/cost records, and SHA256
  manifests will be added under `results/second_round/` after recovery closes.

This marker allows repository organization to proceed without presenting the
current result set as complete.
