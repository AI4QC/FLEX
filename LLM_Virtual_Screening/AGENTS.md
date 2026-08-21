# Virtual Screening Module Guide

- P0-P4 are paired Prompt/context variants over the same frozen candidate
  cards and part order. Scientific Prompt differences must not be mixed with
  provider-specific output-format fixes.
- P0 is the baseline; P1 adds the positive case; P2 adds positive, negative,
  and mixed cases; P3 adds reviewed transferable insights; P4 adds optional,
  grounded innovation hypotheses.
- Use exact current-batch candidate IDs and copied SMILES only. Strict local
  validation is the acceptance authority.
- Keep candidate pools, batches, prompts, schemas, requests, raw responses,
  selections, validations, repair receipts, and accepted composites traceable
  through hashes and run IDs.
- Never load credentials from tracked files. Do not call a provider, rerun a
  success, expose private review data, or choose purchase/test candidates
  without explicit approval.
- Missing historical model output remains missing. Reconstruction metadata is
  not a substitute for a selection file.
