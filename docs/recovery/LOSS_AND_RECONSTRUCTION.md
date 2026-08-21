# Loss and Reconstruction Record

## Incident

The previous H-drive project tree was deleted during an unrelated local command
accident. DiskGenius recovery was copied to `D:\H_1` and audited separately.

## Recovery evidence

- Audit workspace: `D:\FLEX_recovery_audit_20260821`
- Indexed DiskGenius files: 621,926
- Complete canonical screening files recovered from DiskGenius: none
- Incomplete screening fragments quarantined: three
- GitHub baseline: restored exactly at `d3956a3`
- Codex session history: retains Prompt text, patches, commands, counts, paths,
  and validation receipts used for reconstruction

## Policy

Every reconstructed file must declare its evidence source in this document or
an adjacent README/manifest. Counts and hashes may document historical state,
but they are insufficient to recreate lost row content.

## Reconstructed module result

- Canonical module: `LLM_Virtual_Screening/`
- Per-file evidence/hash manifest:
  `LLM_Virtual_Screening/docs/reconstruction_manifest.json`
- Exact Codex patch replay: 53 files and 494 chronological operations
- Full runner recovery: complete baseline plus 42 later diffs, zero failures
- Full validator recovery: strict baseline plus 11 later diffs, zero failures
- Focused offline verification: 76/76 tests passed
- P0-P3 status: scientific text matched against the user-supplied delivery
  copies; maintained files add only shared output-validity guards
- P4 status: reconstructed from exact builder, feedback config, schema, and
  regression-test evidence
- Candidate/batch status: v004 candidate CSV/JSONL hashes match the historical
  manifest exactly; the generated-only 21,131-card fixed 212-part split has
  been deterministically restored and audited

No paid model output was regenerated during reconstruction.
