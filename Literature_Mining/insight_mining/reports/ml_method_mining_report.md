# ML Method Mining Report

## Summary

This report summarizes the current literature-assisted ML method mining results.

Data sources:

- `results/ml/raw/ml_scan_records.csv`
- `results/ml/processed/ml_summary.json`
- `results/ml/figures/`

Core statistics:

- Total scanned records: `5564`
- Successful records: `5564`
- Errors in the current exported ML results: `0`
- ML-relevant papers: `65`
- Papers with quantitative metrics: `21`

## Main Findings

### Task Types

| Task type | Count |
| --- | ---: |
| regression | 36 |
| unknown | 14 |
| classification | 10 |
| optimization | 3 |
| generation | 2 |

Regression is the dominant task type, indicating that current ML literature is still centered on property prediction.

### Algorithms

High-frequency model families include:

- `Random Forest`
- `XGBoost`
- `Gaussian Process`
- `CNN`
- `LSTM`
- `GNN`

Tree models, kernel methods, and neural-network models coexist in the current literature. No single model family fully dominates.

### Featurization

High-frequency featurization routes include:

- `Graph-based`
- `Molecular descriptors`
- `SOAP`
- `SMILES-based`
- `Crystal descriptors`

Graph representations and physically motivated descriptors are both common, supporting a benchmark design that compares descriptor, fingerprint, sequence, and graph representations.

### Target Properties

Frequent target properties include:

- `ionic conductivity`
- `capacity`
- `energy`
- `oxidation potential`
- `voltage`

`ionic conductivity` is the most relevant target for electrolyte-property modeling.

### Metrics

Only `21` papers include quantitative metrics suitable for automated extraction. Algorithm-level performance comparisons should therefore be treated as exploratory summaries, not as a strict benchmark leaderboard.

## Figures

Figures are stored under `results/ml/figures/`:

- `ml_algorithms_top12.png`
- `ml_featurization_top10.png`
- `ml_targets_top12.png`
- `ml_task_types_pie.png`
- `ml_year_trend.png`
- `ml_algo_r2_comparison.png`
- `ml_algo_mae_rmse_comparison.png`
- `ml_metrics_summary_table.png`

## Recommended Use

Use this result line to identify high-frequency model families, featurization schemes, target properties, and papers that deserve manual reading before designing the downstream benchmark and active-learning workflow.
