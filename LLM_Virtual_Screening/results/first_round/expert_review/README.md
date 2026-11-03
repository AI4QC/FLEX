# First-round expert scores

| File | Contents |
|---|---|
| `scores/` | Five complete reviewer score tables |
| `webapp/first_round_scores.csv` | Combined table in the Webapp schema |
| `comment_translations.csv` | English glosses paired with original free-text comments |
| `manifest.json` | File paths, row counts and SHA-256 hashes |

Public reviewer IDs are `reviewer1` through `reviewer5`, shared across rounds.
Original comments are retained in the score tables. English glosses accompany
the original wording in `comment_translations.csv`; the clarified gloss for
`reviewer5 / B039` reads: "The additive cannot act on both the positive and
negative electrodes simultaneously."

`scripts/prepare_first_round_score_imports.py` builds the combined table from
reviewer files named with public IDs. Its optional `--source-map` argument
accepts a privately maintained JSON mapping from public IDs to source filenames.
