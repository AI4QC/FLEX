# DFT Labels

`dft_labels_24327_webapp.csv` contains one row for every molecule in the final
24,327-molecule space.

- `complete`: all published descriptors are available.
- `pending`: descriptor fields are null and can be populated by a later run.

Rows are keyed by unique `analysis_id`. Load the table with:

```bash
python Webapp/backend/scripts/ingest_dft.py
```
