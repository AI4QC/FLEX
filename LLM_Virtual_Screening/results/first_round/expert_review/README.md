# Pilot Review Expert Scores

- `scores/` contains five complete reviewer score tables with English comments.
- `webapp/first_round_scores.csv` combines the scores and English comments in the Webapp schema.
- `comment_translations.csv` lists the English translations of 18 comments by reviewer and blind ID.
- `manifest.json` records file paths, row counts, and SHA-256 hashes.

The public score tables use the same translations as `comment_translations.csv`.
This includes the clarified wording for `reviewer5 / P039` (source blind ID
`B039`), “The additive cannot act on both the positive and negative electrodes
simultaneously.”

The stable public IDs are `reviewer1` through `reviewer5` in both Pilot review
and Feedback review. The [naming map](../../../../data/naming_map.csv) links
published candidate names to their source identifiers.
To rebuild the public tables from local source files, run
`scripts/prepare_first_round_score_imports.py` with `--source-dir`, an empty
`--output-dir`, and `--comment-translations` pointing to the public translation
CSV. Use `--source-map` to supply a local JSON mapping from public reviewer IDs
to source filenames when the filenames differ from the script defaults.
