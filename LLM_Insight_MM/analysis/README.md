# Analysis Scripts

This directory contains the four post-processing scripts used by the current `LLM_Insight_MM` workflow.

## Scripts

### `01_ml_data_summary.py`

Reads `results/ml/raw/ml_scan_records.csv`, filters ML-relevant papers, and writes:

- `results/ml/processed/ml_relevant_papers.jsonl`
- `results/ml/processed/ml_relevant_papers.csv`
- `results/ml/processed/ml_summary.json`

Run:

```bash
python analysis/scripts/01_ml_data_summary.py
```

### `02_ml_visualization.py`

Reads `results/ml/processed/ml_summary.json` and generates ML method distribution figures:

- `results/ml/figures/ml_algorithms_top12.png`
- `results/ml/figures/ml_featurization_top10.png`
- `results/ml/figures/ml_targets_top12.png`
- `results/ml/figures/ml_task_types_pie.png`
- `results/ml/figures/ml_year_trend.png`

Run:

```bash
python analysis/scripts/02_ml_visualization.py
```

### `03_ml_metrics_comparison.py`

Reads `results/ml/raw/ml_scan_records.csv`, collects papers with reported `R2`, `MAE`, or `RMSE`, and generates exploratory performance comparison figures:

- `results/ml/figures/ml_algo_r2_comparison.png`
- `results/ml/figures/ml_algo_mae_rmse_comparison.png`
- `results/ml/figures/ml_metrics_summary_table.png`

Run:

```bash
python analysis/scripts/03_ml_metrics_comparison.py
```

### `04_electrolyte_cleanup.py`

Reads `results/electrolyte/raw/electrolyte_insight_records_raw.jsonl`, deduplicates by `doc_id`, and writes:

- `results/electrolyte/processed/electrolyte_insight_records_cleaned.jsonl`
- `results/electrolyte/processed/electrolyte_summary.json`

Run:

```bash
python analysis/scripts/04_electrolyte_cleanup.py
```

## Recommended Order

```bash
python analysis/scripts/01_ml_data_summary.py
python analysis/scripts/02_ml_visualization.py
python analysis/scripts/03_ml_metrics_comparison.py
python analysis/scripts/04_electrolyte_cleanup.py
```
