# Pilot Review Expert Scores

- `scores/`: five complete reviewer score tables.
- `webapp/first_round_scores.csv`: combined table using the current Webapp schema.
- `comment_translations.csv`: English glosses for the free-text comments.
- `manifest.json`: file paths, row counts, and SHA-256 hashes.

One reviewer wrote their comments in Chinese. Those are kept exactly as written -
`scores/` holds the reviewer tables byte for byte, which is the point of
`scripts/prepare_first_round_score_imports.py` - so the English lives beside them
in `comment_translations.csv`, with the original wording in the same row.

The glosses are a reading aid, not the record. The clarified wording for
`reviewer5 / P039` (original `B039`) is `添加剂不能同时作用正负极`: "The additive cannot act on both the
positive and negative electrodes simultaneously." The original wording remains
in the source comment column.

The stable public IDs are `reviewer1` through `reviewer5` in both Pilot review
and Feedback review. The [naming map](../../../../data/naming_map.csv) links
published candidate names to their source identifiers.
The source filename lookup is retained only in ignored local storage. To rebuild
from private source filenames, pass `--source-map path/to/local-map.json` to
`prepare_first_round_score_imports.py`; the JSON maps public IDs to source
filenames. Without that option, source filenames use the public IDs directly.
The map changes input lookup only. It is never emitted into the public manifest.
