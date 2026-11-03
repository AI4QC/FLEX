# Paper closeout: review branch

Status: author-reviewed repository preparation; branch commit/push/PR authorized, 4 November 2026.
The authorized publication action is a review-branch commit and PR. No default-
branch merge, release/DOI, live database write, model call or new
scientific calculation is authorized by this step. The original audit remains in the local
research checkout; this report describes the current public branch. The user
separately authorized HF upload to the existing private dataset; the verified
deposit is documented in `hf_release_plan.md`.

## Branch and original changes

The branch `paper/closeout-20261103` was created from fetched `origin/main`,
commit `9a0060223751c09e75d6200479dc66ce181f8624`, at
`https://github.com/AI4QC/FLEX`. The earlier research checkout remains intact.
Its six modified tracked files and three archived manifests were not reset or
silently carried into this branch. Its previous HEAD was one merge commit behind
origin/main, with the same committed tree.

The six modifications concerned the screening README, DFT-export documentation,
two DFT-export provenance files, the candidate-pool default source and a dry-run
command. The 24,327-row export's descriptor and identity values were unchanged;
23,505 rows had source-export metadata changes. The three absent manifests were
found in the local archive and matched their former JSON content. None of these
historical observations authorizes replacing scientific data in this branch.

## Implemented packages

| Package | Content and evidence |
|---|---|
| Committee and P5 | Actual accepted prompt versions, blinded-assessment summaries, operative rules, frozen P5 JSON, rankings, composition, availability and model support. See [curation](curation.md) and the [81-entry disposition](curation_sources.csv). |
| Validation | Tested DFT/MD tables, optimized geometries, the final 13-identity ABC check, and a portable offline numerical assembler. D5 and remote execution wrappers were not promoted. |
| Experimental and Source Data | Selected cell identities, endpoints, representative traces and four main-figure Excel workbooks. See [Source Data](source_data.md). |
| Reviewer identities | Public data use reviewer1 through reviewer5. Scores, comments, scientific columns and embedded candidate data are preserved. The mapping and restoration checkpoint are local only. See [anonymization](reviewer_anonymization.md). |
| HF inventory | [Accepted-only manifest](hf_release_manifest.csv), with file sizes, hashes and acceptance evidence. The manifest lists 16,010 files totalling 528,903,967 source bytes (including three stored gzip trace archives), a measured update to the earlier approximate 0.3 GB estimate. It is now deposited as 13 objects (133,138,673 bytes) under `paper_evidence/2026-11-04` in the private AI4QC/FLEX-Literature dataset. All remote objects were downloaded and hash-verified; pre-existing contents and visibility were unchanged. Model payloads, failed/unselected attempts, smoke runs and full trajectories are excluded. |

The actual P5 prompt is a JSON object, so its preserved internal version name
uses `li_metal_additive_v009_p6.json`, not a misleading JSONL extension. Paper P5
and internal P6 are explicitly mapped. The earlier root-config committee prompts
were not substituted for the templates used in accepted A2/B2 requests.

Four proprietary experimental files were previously moved without overwriting into the
ignored `LLM_Virtual_Screening/data/experimental/raw/` directory. Before/after
SHA256 values agree; their total size is 114,008,778 bytes. Only
`raw_manifest.csv` is public. Original file names and relocation receipts remain
local. Their authoritative stable archive is now declared in the experimental
README/provenance/raw inventory; the worktree copies are non-authoritative.
The additional adopted Final workbook was verified against its source export:
269 capacity and 269 CE rows, plus 78,150 and 74,697 floating-current points.
The stable raw inventory now has five originals totalling 126,611,800 bytes.
No original file was deleted. Reviewer-file renames also preserve content.

The original owner's demonstration GIF and MP4 and their README links are
retained by the user's latest decision. The GIF visibly contains a legacy review
handle. This retained legacy content is recorded here; it is not represented as an anonymized new
recording. The media were restored byte-for-byte after a temporary local move.

## Checks

On 4 November the complete branch-local screening suite passed 97 tests and
the full backend suite passed 72 tests in an isolated test database. The latter
reported two dependency deprecation warnings. The prior affected-backend run
passed 38 tests. The full frontend suite passed 25 tests and TypeScript
checking passed using Node 24. HTML checks exercised fourteen
CSV exports and two filled-form reopenings. Reviewer validation compared 375
score rows and 18 translated-comment rows cell by cell; only identifier fields
changed. Public curation matched 1,060 accepted P5 receipts and 212 batch hashes,
51 public source bindings, and four frozen plot-input tables.

English-only checking has an optional `--include-untracked` mode so files can be
checked before staging. The all-manifest sweep now uses tracked and non-ignored
untracked paths, rather than traversing ignored local recovery/campaign folders.
The repository's existing `* -text` attribute prevents line-ending conversion;
this preserves the frozen P5 prompt's original SHA256.

The maintained manifest set passes. The broad `--all` sweep also includes an
explicitly superseded reconstruction snapshot (25 mismatches and three absent
legacy entries), plus one pre-existing RAG line-ending mismatch. The two source
manifests and the RAG data file are byte-identical to origin/main; they were not
rehashed to conceal historical drift. Current curated packages are separately
verified against their actual bytes. Final English-only checking passed, including untracked public files (20
existing intentional-language exceptions). The maintained set has 39 passing
entries; the all-manifest run has 258 passing entries plus the historical
25 mismatches, one line-ending mismatch and three missing entries described
above. Source Data checks cover 43 Git exports, four workbook files and three
external trace hashes. Credential scanning covers changed/new text and XLSX
XML parts. The explicitly requested canonical local-originals directory is
the sole allowed private absolute path. API.txt was excluded before reading.
This does not claim a privacy scan of old binary media or Git history. HF
source bodies were separately scanned before the authorized private deposit.
Source Data saved-file verification compared 467,464 source cells with zero
numeric difference; all 24 worksheets were rendered. The root additionally
inspected F2e, F3d, F4b and F6b. Git whitespace checking passes with CRLF
recognized as line endings; frozen source bytes are not normalized. Existing generation dependency
and knowledge-graph environment issues from the previous audit are not repaired
by changing scientific methods or installing unrelated dependencies here.

## Items for review, not concealed as completed science

1. F2e's saved source contains fifteen direct representation metrics but no exact
   original overall-score table. The workbook preserves these inputs and makes
   any displayed-score reconstruction explicit; it does not claim pixel-exact
   recovery of the original raster.
2. F5 remains a placeholder and is excluded. S04 now uses the source union
   count 78; its redraw belongs to the plotting window. The approved final SI
   has 34 figures, with support-only S31 and ABC S34. The repository mapping
   still records the last checked 35-figure snapshot pending writing-window
   completion; that update will be a separate commit in the same PR. Frozen
   numerical filenames need not be renamed to reflect manuscript numbering.

F3d uses the two expert labels Expert1 and Expert2, as confirmed by the user.
The original scores and equal weighting are unchanged. These identifiers are
separate from the five candidate-reviewer identifiers.

## Proposed PR note and next action

This branch adds the accepted post-screening paper data, anonymous reviewer
identifiers, numerical reproduction entry points and main-figure Source Data.
It leaves the owner's existing demo media unchanged; legacy review handles in
those recordings can be addressed separately by the maintainer.

The user approved commit, push of `paper/closeout-20261103`, and a PR for the
maintainer to review and merge. Do not merge into main. The separately
authorized HF deposit is complete; release/DOI creation remains excluded. All manuscript/Overleaf changes belong
to the writing window. SI numbering will be updated by a follow-up commit
in the same PR after that window finalizes the merged 34-figure SI.
