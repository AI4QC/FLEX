# Project Handoff

Last verified: 2026-08-22

## Current state

- GitHub `main` was restored at commit
  `d3956a333f64fbd4dd71064663cacfb1894e4a8b`.
- The remote repository did not contain `LLM_Virtual_Screening` on `main` or
  `feat/final-822-to-24327-space-refresh`.
- DiskGenius recovery preserved many paths and logical sizes but sampled named
  screening/experiment files were zero-filled. Three incomplete screening
  fragments were quarantined with hashes; none is a canonical model output.
- The virtual-screening module is being reconstructed from exact Codex session
  records and user-provided Prompt references.

## Reconstruction scope

1. Restore P0-P4, including first-round context placeholders and the full
   second-round Prompt/context engineering logic.
2. Restore strict candidate-ID/SMILES validation, fixed-batch payload creation,
   provider-safe resumable execution, copy-only repair, usage reporting, and
   accepted-composite generation.
3. Keep missing paid outputs explicitly missing. Do not infer candidate rows
   from counts, hashes, rankings, or summaries.

## Known historical protocol facts

- Target: `long_life_li_metal_battery_additive`.
- Fixed split: 21,131 candidate cards, 212 parts (211 x 100 plus one x 31),
  shuffled once with seed `20260615`.
- Common settings: `temperature=0.5`, `top_p=1`, `max_tokens=12000`.
- P0 is the first-round scientific baseline. P1 adds positive experimental
  feedback; P2 adds positive, negative, and mixed feedback; P3 adds transferable
  human insight; P4 adds constrained innovation statements with basis and risk.
- Qwen and MiniMax disable thinking; Claude uses no extended thinking; Gemini
  uses low thinking; GPT clean authority uses reasoning effort none.

These are reconstruction facts, not proof that missing run artifacts survived.
