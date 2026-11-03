# Reviewer anonymization

The public reviewer identifiers are `reviewer1` through `reviewer5`, allocated
once and reused across rounds. The private source lookup and original edited
files remain only in ignored local recovery storage. No identity lookup is
published here. Existing Git history has not been rewritten.

## Scope and inventory

The audit identified 20 genuine reference files, eight second-round schema
artifacts, and 14 unrelated literature/SVG token matches. The 14 false-positive
files were left byte-identical to HEAD. No global token replacement was used.

The 20 genuine references are accounted for as follows. Paths in this table
describe the public layout after anonymization.

| Area | Files | Count |
|---|---|---:|
| Screening documentation | `LLM_Virtual_Screening/README.md`, `LLM_Virtual_Screening/docs/first_round_reference.md` | 2 |
| First-round package | `LLM_Virtual_Screening/results/first_round/expert_review/README.md`, `manifest.json`, `comment_translations.csv`, `webapp/first_round_scores.csv` | 4 |
| First-round original scores | The five `scores/reviewer1.csv` through `scores/reviewer5.csv` files under that package | 5 |
| Source preparation | `LLM_Virtual_Screening/scripts/prepare_first_round_score_imports.py` | 1 |
| Web documentation | `Webapp/README.md`, `docs/demo.md` | 2 |
| Backend examples and fixtures | `Webapp/backend/scripts/ingest.py`, `seed_demo.py`, `Webapp/backend/tests/conftest.py`, `test_account_creation.py`, `test_api.py` | 5 |
| Language exception | `scripts/check_english_only.py` | 1 |

The screening module README is integrated by the main closeout task; the other
19 files are covered by this implementation. Test identities and display names
are synthetic. Public filenames, manifests, CSV reviewer cells, examples and
the language-check allowlist use the same five public IDs.

All eight second-round artifacts under
`LLM_Virtual_Screening/results/second_round/expert_review/` were inspected:

| File | Result |
|---|---|
| `README.md` | Documents stable IDs and unassigned blank inputs. |
| `manifest.json` | Updated checksums for the README and HTML. |
| `insight_blind_pilot.csv` | Unchanged source cards; no populated reviewer field. |
| `p4_molecule_review.csv` | Unchanged blank score form; no populated reviewer field. |
| `p4_pubchem_identity.csv` | Unchanged molecular identity data, not reviewer identities. |
| `p4_review_pool_internal.csv` | Unchanged source table; no populated reviewer field. |
| `second_round_expert_review.html` | Blank or five-ID selector; CSV and filled-HTML exports use the selected public ID. |
| `second_round_review_sample.xlsx` | Unchanged workbook; no populated reviewer identifier or creator/last-modified-by metadata found in workbook XML. |

The matching HTML generator,
`LLM_Virtual_Screening/scripts/build_second_round_review_html.py`, was updated
with the same form and export behavior. A restored unsupported reviewer value
is cleared while its stored scores and comments remain. No reviewer assignment
was invented for a blank form.

## Values and reproduction

All five original score files, containing 75 rows each, retain exactly their
original bytes after the filename changes: 375 score rows in total. All 375
combined Webapp rows and all 18 translation rows were compared cell by cell;
only the reviewer field changed. Scores, decisions, blind labels and comments
are unchanged. The first-round manifest's seven file hashes were verified.

The five second-round CSV/workbook data files retain their original bytes.
The HTML's complete embedded scientific JSON is unchanged. All six
second-round manifest hashes were verified after the documentation/form edits.

`prepare_first_round_score_imports.py` defaults to public source filenames.
Its optional `--source-map` reads a local JSON object from public IDs to private
source filenames. The mapping is not written into outputs. Duplicate source
files, directory-valued filenames and non-public reviewer IDs are rejected.
An actual rebuild using the ignored source map reproduced all 375 combined
rows and all five original score files. Four malformed source-map cases
(directory, duplicate file, unsupported ID and empty filename) were rejected
before any output directory was created.

## Existing database compatibility

Source inspection established that `Reviewer.handle` is unique and
`ReviewScore` is unique on `(item_id, reviewer_id)`. The score API derives
`reviewer_id` from the authenticated account. The round loader imports items,
not historical score CSVs, and does not read their reviewer column.

No database migration or account rename was implemented. Existing account
creation leaves an existing handle and password untouched. The demo seeder
now refuses databases containing other reviewer handles, preventing public
file IDs from silently creating parallel accounts at an existing review site.
Any future historical score import must explicitly resolve public IDs to
existing account IDs through a private local lookup.

No existing local or online application database was connected to, read or
written. Backend tests used only their temporary synthetic SQLite database.
Production compatibility is supported by source inspection and isolated tests,
not by an online deployment check.

## Validation and limits

- The affected backend API and account-creation files passed 38 tests, with two
  existing dependency deprecation warnings. An initial captured run had one
  order-dependent test failure because a prior API fixture retained the same
  synthetic handle. The account idempotence test now uses its own handle; the
  complete affected-file rerun passed.
- Node VM execution exercised 14 CSV export cases: blank, each of the five
  public IDs, and an unsupported saved identity, across both task types. Each
  molecule export contains 74 data rows and each insight export contains 40.
  Saved scores/comments survived, and filled HTML was exported and reopened
  twice with updated public IDs intact. This is a runtime test, not browser
  layout or pixel verification.
- The builder template exactly matches the shipped HTML around the unchanged
  embedded scientific data. Data-preservation checks and all 13 referenced
  manifest hashes passed.
- The main closeout task inspected the historical GIF and confirmed a visible
  historical reviewer handle. The user explicitly chose to retain the existing
  GIF/MP4 demonstration unchanged. Its original links and recording description
  are retained, with the documentation describing the on-screen handle in
  general terms. The future PR must note that a historical reviewer handle remains visible;
  this user decision is not a release blocker. No anonymous replacement video is claimed.

These checks cover the inventoried reviewer identifiers and schema behavior.
They do not establish that every historical image, free-text record or file in
Git history is anonymous. No API/provider campaign, staging, commit, push,
publication or history rewrite was performed by this package.
