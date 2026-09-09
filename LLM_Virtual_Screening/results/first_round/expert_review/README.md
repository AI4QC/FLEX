# First-Round Expert Scores

- `scores/`: five complete reviewer score tables.
- `webapp/first_round_scores.csv`: combined table using the current Webapp schema.
- `comment_translations.csv`: English glosses for the free-text comments.
- `manifest.json`: file paths, row counts, and SHA-256 hashes.

One reviewer wrote their comments in Chinese. Those are kept exactly as written -
`scores/` holds the reviewer tables byte for byte, which is the point of
`scripts/prepare_first_round_score_imports.py` - so the English lives beside them
in `comment_translations.csv`, with the original wording in the same row.

The glosses are a reading aid, not the record. The clarified wording for
`zlw / B039` is `添加剂不能同时作用正负极`: "The additive cannot act on both the
positive and negative electrodes simultaneously." The original wording remains
in the source comment column.
