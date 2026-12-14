# Literature Insight Mining

This module uses large language models to extract research methods and
electrolyte design principles from the literature. The sibling `../molecule_extraction/` workflow
focuses on molecule extraction and seed-set construction.

## Scope

- ML method mining: identify electrolyte-related ML papers and summarize algorithms, featurizations, targets, and reported metrics.
- Electrolyte insight mining: extract target properties, screening criteria, computational descriptors, and structure-property relations from broader electrolyte literature.

## Layout

```text
Literature_Mining/insight_mining/
|-- src/                         # Core pipeline modules
|-- analysis/
|   |-- README.md
|   |-- requirements.txt
|   `-- scripts/
|       |-- 01_ml_data_summary.py
|       |-- 02_ml_visualization.py
|       |-- 03_ml_metrics_comparison.py
|       `-- 04_electrolyte_cleanup.py
|-- results/
|   |-- ml/
|   |   |-- processed/
|   |   `-- figures/
|   `-- electrolyte/
|       `-- processed/
|-- reports/
|   |-- ml_method_mining_report.md
|   |-- electrolyte_insight_report.md
|   `-- results_guide.md
|-- run_ml_paper_scan.py
|-- run_electrolyte_insight.py
|-- config.example.json
`-- README.md
```

## Key Results

ML method mining currently reports:

- Total scanned records: `5564`
- ML-relevant papers: `65`
- Papers with quantitative metrics: `21`
- Main task type: regression
- Frequent model families: `Random Forest`, `XGBoost`, `Gaussian Process`, `CNN`, `LSTM`, and `GNN`
- Frequent featurization routes: graph-based representations, molecular descriptors, SOAP, SMILES-based embeddings, and crystal descriptors

Electrolyte insight mining currently reports:

- Raw records: `16814`
- Unique documents after cleaning: `6321`
- Cleaned successful records: `6284`
- Electrolyte-relevant records: `4228`
- Frequent target properties include ionic conductivity, oxidation stability, electrochemical stability window, and thermal stability.
- Frequent computational descriptors include binding energy, HOMO/LUMO, coordination number, RDF, diffusion coefficient, and solvation energy.

Raw scan outputs remain local/archive artifacts. The repository keeps cleaned
records, summaries, reports, and figures needed for review.

## Recommended Reading

1. `reports/ml_method_mining_report.md`
2. `reports/electrolyte_insight_report.md`
3. `reports/results_guide.md`
4. `analysis/README.md`

## Run

Install dependencies:

```bash
pip install requests pandas matplotlib seaborn PyMuPDF
pip install -e .   # registers the module names; imports fail without it
```

Copy the [example configuration](config.example.json) to a local file and set
its corpus and output paths. Set `llm.base_url` and `llm.model` to your
OpenAI-compatible Chat Completions endpoint and model identifier, or set the
corresponding `FLEX_LLM_BASE_URL` and `FLEX_LLM_MODEL` environment variables.
The credential goes in `FLEX_LLM_API_KEY` by default. Set `llm.api_key_env` to
use a different variable. Configure `llm.enable_thinking` only for an endpoint
that accepts the option.

Run every command from the repository root.

Run the main scans:

```bash
python Literature_Mining/insight_mining/run_ml_paper_scan.py --config /path/to/config.local.json
python Literature_Mining/insight_mining/run_electrolyte_insight.py --config /path/to/config.local.json
```

Rebuild processed summaries and figures:

```bash
python Literature_Mining/insight_mining/analysis/scripts/01_ml_data_summary.py
python Literature_Mining/insight_mining/analysis/scripts/02_ml_visualization.py
python Literature_Mining/insight_mining/analysis/scripts/03_ml_metrics_comparison.py
python Literature_Mining/insight_mining/analysis/scripts/04_electrolyte_cleanup.py
```
