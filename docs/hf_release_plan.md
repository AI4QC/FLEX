# Accepted-record Hugging Face inventory

Uploaded on 4 November 2026 to the existing **private** [FLEX-Literature dataset](https://huggingface.co/datasets/AI4QC/FLEX-Literature/tree/e611c7e62aa5ab25ff3724d9e8990e59972586c6/paper_evidence/2026-11-04). Access requires dataset permission. The isolated `paper_evidence/2026-11-04/` directory contains 13 objects totalling 133,138,673 bytes: six category ZIPs, three trace gzip files, and four metadata files. All 13 remote objects were downloaded at revision `e611c7e62aa5ab25ff3724d9e8990e59972586c6` and their SHA256 values matched. Existing top-level literature contents and private visibility were unchanged. No DOI was created. Source sizes below count retained bytes before ZIP packaging. The earlier approximately 0.3 GB figure was a preliminary estimate; the exact retained set is 0.529 GB (decimal), 16010 files. The added three selected electrochemical trace archives contribute 32,198,766 bytes; their compressed source bytes are counted as stored.

| Category | Files | Bytes |
|---|---:|---:|
| Experimental selected traces | 3 | 32,198,766 |
| Committee accepted | 58 | 28,751,303 |
| DFT selected endpoints | 210 | 12,970,820 |
| Frozen prompt batches | 641 | 49,281,842 |
| MD accepted inputs and analyses | 94 | 28,777,102 |
| P1-P4 accepted | 12,884 | 242,618,513 |
| P5 accepted | 2,120 | 134,305,621 |

The [file manifest](hf_release_manifest.csv) records source locator, original member path, size, SHA256, acceptance basis, actual `hf_object` and `archive_member`. `project/` locates the local research checkout and `figure_sources/` the local accepted calculation handoff; neither is an instruction to access a public URL. The SHA256 column describes the current source bytes. Archive hashes are recorded in the deposited `SHA256SUMS` and `artifacts.json`. Resolve every `hf_object` at the immutable revision above; extract its `archive_member` when non-empty. The retained `proposed_hf_path` is the original logical member name, not a standalone remote URL.

The experimental manifest records the dataset URL, immutable revision and authenticated download URL for each trace. Git retains source hashes and the remote object/member mapping. `publication_worktree/` identifies the retained
local publication checkout. The three `.csv.gz` files are ignored by Git.

## Selection rules

- P1-P4: 4,240 selected model/phase/batch records, resolved from the accepted-parts indexes. Raw responses, their accepted selections and validation records are retained; 164 historical accepted SMILES-copy repair receipts preserve that older method, rather than concealing it. No new repair was performed.
- P5: 1,060 accepted model/batch responses and selections, resolved from final accepted markers. The request payloads, unused attempts, fees and runtime ledgers are excluded.
- Committee: 29 first-valid accepted stages from official_v2, with the corresponding request and result. Earlier committee runs and rejected attempts are excluded.
- Frozen prompt batches: the preserved rebuilt_20260822 card/split package, including its source and split manifests. These are batch inputs, not the 1.1 GB provider-payload collection.
- DFT: selected tested endpoints and geometry handoff, plus hash-matched final ABC endpoints referenced by the accepted results source table. The rejected D6 product is excluded. Normal termination alone was not used as acceptance evidence. Final chosen frequency/SP logs and XYZ are listed; checkpoints and scratch are excluded.
- Experimental traces: only the 84 previously verified paper-selected Li-Cu, Li-Li and floating-current traces, with original row order. Endpoints, cell IDs, cycling and voltage reference tables remain in Git. No raw workbook or extra cells are included.
- MD: sources of the accepted manuscript systems table, corresponding summaries and saved inputs/final structures. No complete trajectories, superseded charge campaign or runtime submission receipts are included.

A selected accepted response may physically live in a historical retry directory. The manifest retains that final accepted outcome only; it does not publish the failed/unselected retry history. File counts include selections and validation evidence as well as raw responses, which is one reason they exceed a response-only estimate.

Before upload, all 16,010 source files and archive members were hashed and scanned for credential patterns; independent review passed. Accepted records can retain historical runtime metadata; this private deposit does not claim complete metadata anonymity or unrestricted public access. No API.txt was read or copied.
