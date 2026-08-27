# Screening Campaign Status

The second-round P1-P4 multi-model campaign is **frozen**. Strict-valid
failed-batch recovery has closed, and the five-model accepted composites,
rankings, consensus sets and comparative summaries are published under
`results/second_round/` with SHA256 manifests.

**Expert scoring is what remains in progress.** The review materials in
`results/second_round/expert_review/` are blank blinded forms. Expert scores,
agreement statistics, final candidate priorities, and the P1-P4 insight
radar/comparison panels are added only after review closes.
`results/second_round/README.md` is the authority on what that directory holds.

Publication boundary, unchanged:

- Runtime requests, raw responses, validations, retry artifacts, logs, and API
  credentials remain local and ignored.
- Strict-valid successes are frozen and never rerun.
- Only validator-proven SMILES-copy errors may be repaired mechanically with a
  hash receipt; all other unresolved batches require the original model and
  Prompt settings.

This marker exists so that a reader who lands here is told which part of the
campaign is settled and which is not, rather than inferring it from a directory
listing.
