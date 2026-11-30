# Results Guide

This guide summarizes the result files currently used by literature insight mining.

## ML Method Mining

### Raw

- `results/ml/raw/ml_scan_records.csv`

This is the current raw export for ML method mining.

### Processed

- `results/ml/processed/ml_relevant_papers.jsonl`
- `results/ml/processed/ml_relevant_papers.csv`
- `results/ml/processed/ml_summary.json`

Use `ml_relevant_papers.*` for manual review and `ml_summary.json` for statistics and figure generation.

### Figures

- `results/ml/figures/ml_algorithms_top12.png`
- `results/ml/figures/ml_featurization_top10.png`
- `results/ml/figures/ml_targets_top12.png`
- `results/ml/figures/ml_task_types_pie.png`
- `results/ml/figures/ml_year_trend.png`
- `results/ml/figures/ml_algo_r2_comparison.png`
- `results/ml/figures/ml_algo_mae_rmse_comparison.png`
- `results/ml/figures/ml_metrics_summary_table.png`

## Electrolyte Insight Mining

### Raw

- `results/electrolyte/raw/electrolyte_insight_records_raw.jsonl`
- `results/electrolyte/raw/electrolyte_scan.log`
- `results/electrolyte/raw/electrolyte_run_summary.json`

Raw files preserve original scan records and logs. They should not be used directly for final document-level counts.

### Processed

- `results/electrolyte/processed/electrolyte_insight_records_cleaned.jsonl`
- `results/electrolyte/processed/electrolyte_summary.json`

These are the preferred files for internal reporting.

## Recommended Citation Order

1. `reports/ml_method_mining_report.md`
2. `reports/electrolyte_insight_report.md`
3. `results/ml/processed/ml_summary.json`
4. `results/electrolyte/processed/electrolyte_summary.json`
