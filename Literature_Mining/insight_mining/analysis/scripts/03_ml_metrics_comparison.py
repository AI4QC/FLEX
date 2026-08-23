"""
Generate comparison charts for ML papers with reported metrics.

Run from project root:
    python analysis/scripts/03_ml_metrics_comparison.py
"""
import json
import csv
from pathlib import Path
from collections import defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


COLOR_BLUE = "#3B5B92"
COLOR_RED = "#B84A4A"
COLOR_GREEN = "#2F7F6F"
COLOR_GRAY = "#6F7782"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "font.size": 10.5,
    "axes.titlesize": 12.5,
    "axes.labelsize": 11,
    "xtick.labelsize": 9.5,
    "ytick.labelsize": 9.5,
    "legend.fontsize": 9.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.linewidth": 0.8,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})


def load_ml_papers(path: Path) -> list:
    """Load ML-relevant papers from CSV or JSONL"""
    records = []
    with path.open("r", encoding="utf-8") as f:
        first = f.readline()
        f.seek(0)
        if first.startswith("{"):
            for line in f:
                try:
                    records.append(json.loads(line))
                except:
                    continue
        else:
            reader = csv.DictReader(f)
            for row in reader:
                row["is_ml_relevant"] = row.get("is_ml_relevant", "").strip().lower() == "true"
                for k in ["R2", "MAE", "RMSE", "AUC", "relevance_score"]:
                    try:
                        row[k] = float(row[k]) if row.get(k) else None
                    except:
                        row[k] = None
                for k in ["featurization", "algorithms", "targets"]:
                    if isinstance(row.get(k), str):
                        row[k] = [x.strip() for x in row[k].split(";") if x.strip()]
                    elif not isinstance(row.get(k), list):
                        row[k] = []
                row["metrics"] = {"R2": row.pop("R2", None), "MAE": row.pop("MAE", None),
                                  "RMSE": row.pop("RMSE", None), "AUC": row.pop("AUC", None)}
                records.append(row)
    return [r for r in records if r.get("is_ml_relevant") is True]


ALGO_ALIAS = {
    "RandomForest": "RF", "Random Forest": "RF", "Random forest": "RF",
    "GPR": "GP", "Gaussian Process Regression": "GP", "Gaussian Process": "GP",
    "Gaussian process regression (kernel-based with Bayesian inference)": "GP",
    "ANN": "ANN", "Artificial Neural Network": "ANN", "artificial neural network": "ANN",
    "Artificial Neural Network (ANN)": "ANN",
    "XGBoost": "XGBoost",
    "SVM": "SVM", "SVR": "SVM", "Support vector machine": "SVM",
    "Support Vector Machine (SVM)": "SVM", "support vector machines": "SVM",
    "CNN": "CNN", "LSTM": "LSTM", "GNN": "GNN", "GCN": "GNN", "CGCNN": "GNN",
    "DNN": "DNN", "Deep Neural Network": "DNN", "Deep Neural Networks": "DNN",
    "KRR": "KRR", "LightGBM": "LightGBM", "GBR": "GBR",
    "Gradient Boosted Regression (GBR)": "GBR",
    "Neural Network Potential (NNP)": "NNP", "DeePMD": "NNP",
    "Deep Potential (DeePMD)": "NNP", "Deep Neural Network Potential": "NNP",
    "MTP (Moment Tensor Potential)": "MTP", "MTP": "MTP",
    "Equivariant Graph Neural Network": "GNN",
    "Message-passing neural network": "GNN",
    "CrabNet": "CrabNet", "BERT": "BERT",
    "Kernel-based ML model": "KRR",
    "Bayesian linear regression": "BLR",
    "Linear regression": "LR", "Linear Regression": "LR",
    "Bagging": "Bagging", "Boosting": "Boosting",
}


def normalize_algo(name: str) -> str:
    return ALGO_ALIAS.get(name, name)


def collect_algo_metrics(papers: list) -> dict:
    """Collect metrics per algorithm"""
    algo_r2 = defaultdict(list)
    algo_mae = defaultdict(list)
    algo_rmse = defaultdict(list)

    for rec in papers:
        m = rec.get("metrics", {})
        r2 = m.get("R2")
        mae = m.get("MAE")
        rmse = m.get("RMSE")

        if not any(v is not None for v in [r2, mae, rmse]):
            continue

        algos = rec.get("algorithms", [])
        for a in algos:
            name = normalize_algo(a)
            if r2 is not None:
                algo_r2[name].append(r2)
            if mae is not None:
                algo_mae[name].append(mae)
            if rmse is not None:
                algo_rmse[name].append(rmse)

    return {"R2": dict(algo_r2), "MAE": dict(algo_mae), "RMSE": dict(algo_rmse)}


def plot_algo_r2(data: dict, output_dir: Path):
    """R2 comparison across algorithms"""
    r2_data = data["R2"]
    if not r2_data:
        print("  [SKIP] No R2 data")
        return

    # Sort by mean R2
    sorted_algos = sorted(r2_data.items(), key=lambda x: np.mean(x[1]), reverse=True)
    names = [a for a, _ in sorted_algos]
    means = [np.mean(v) for _, v in sorted_algos]
    counts = [len(v) for _, v in sorted_algos]

    fig, ax = plt.subplots(figsize=(8.0, 4.8), constrained_layout=True)
    colors = plt.cm.viridis(np.clip(np.array(means), 0, 1))
    bars = ax.bar(range(len(names)), means, color=colors, edgecolor="white", linewidth=0.7)

    for i, (bar, c) in enumerate(zip(bars, counts)):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.01,
                f"{means[i]:.2f}\n(n={c})", ha="center", va="bottom", fontsize=8.2)

    ax.set_xticks(range(len(names)))
    ax.set_xticklabels(names, rotation=35, ha="right")
    ax.set_ylabel("R$^2$")
    ax.set_title("Algorithm Performance Comparison (R$^2$)", loc="left", fontweight="bold", pad=8)
    ax.set_ylim(0, 1.15)
    ax.axhline(y=0.9, color=COLOR_GREEN, linestyle="--", alpha=0.5, linewidth=1.0, label="R$^2$ = 0.9")
    ax.legend(frameon=False)
    ax.grid(axis="y", color="#D7DCE2", linewidth=0.6, alpha=0.8)
    ax.set_axisbelow(True)

    plt.savefig(output_dir / "ml_algo_r2_comparison.png", dpi=300, bbox_inches="tight")
    plt.close()
    print("  [OK] ml_algo_r2_comparison.png")


def plot_algo_mae_rmse(data: dict, output_dir: Path):
    """MAE and RMSE comparison (grouped bar)"""
    mae_data = data["MAE"]
    rmse_data = data["RMSE"]

    all_algos = sorted(set(list(mae_data.keys()) + list(rmse_data.keys())))
    if not all_algos:
        print("  [SKIP] No MAE/RMSE data")
        return

    mae_means = [np.mean(mae_data.get(a, [0])) if a in mae_data else 0 for a in all_algos]
    rmse_means = [np.mean(rmse_data.get(a, [0])) if a in rmse_data else 0 for a in all_algos]

    x = np.arange(len(all_algos))
    width = 0.35

    fig, ax = plt.subplots(figsize=(8.4, 4.8), constrained_layout=True)
    ax.bar(x - width / 2, mae_means, width, label="MAE", color=COLOR_BLUE, alpha=0.92, edgecolor="white", linewidth=0.6)
    ax.bar(x + width / 2, rmse_means, width, label="RMSE", color=COLOR_RED, alpha=0.92, edgecolor="white", linewidth=0.6)

    ax.set_xticks(x)
    ax.set_xticklabels(all_algos, rotation=35, ha="right")
    ax.set_ylabel("Reported error value")
    ax.set_title("Algorithm Error Metrics (MAE / RMSE)", loc="left", fontweight="bold", pad=8)
    ax.legend(frameon=False)
    ax.grid(axis="y", color="#D7DCE2", linewidth=0.6, alpha=0.8)
    ax.set_axisbelow(True)

    plt.savefig(output_dir / "ml_algo_mae_rmse_comparison.png", dpi=300, bbox_inches="tight")
    plt.close()
    print("  [OK] ml_algo_mae_rmse_comparison.png")


def plot_summary_table(papers: list, output_dir: Path):
    """Generate a summary table image of papers with metrics"""
    rows = []
    for rec in papers:
        m = rec.get("metrics", {})
        r2, mae, rmse = m.get("R2"), m.get("MAE"), m.get("RMSE")
        if not any(v is not None for v in [r2, mae, rmse]):
            continue
        algos = rec.get("algorithms", [])
        targets = rec.get("targets", [])
        rows.append({
            "Paper": rec.get("doc_id", "")[:35],
            "Algorithms": ", ".join(normalize_algo(a) for a in algos[:3]),
            "Targets": ", ".join(targets[:2]),
            "R2": f"{r2:.3f}" if r2 is not None else "-",
            "MAE": f"{mae:.3f}" if mae is not None else "-",
            "RMSE": f"{rmse:.3f}" if rmse is not None else "-",
        })

    if not rows:
        return

    fig, ax = plt.subplots(figsize=(12.0, max(5.8, len(rows) * 0.42 + 1.2)), constrained_layout=True)
    ax.axis("off")

    cols = ["Paper", "Algorithms", "Targets", "R2", "MAE", "RMSE"]
    cell_text = [[r[c] for c in cols] for r in rows]

    table = ax.table(cellText=cell_text, colLabels=cols, loc="center",
                     cellLoc="center", colColours=[COLOR_BLUE] * 6)
    table.auto_set_font_size(False)
    table.set_fontsize(7.4)
    table.scale(1.0, 1.35)

    for (row, col), cell in table.get_celld().items():
        if row == 0:
            cell.set_text_props(color="white", fontweight="bold")
        elif row % 2 == 0:
            cell.set_facecolor("#F3F5F7")
        cell.set_edgecolor("#D0D5DB")
        cell.set_linewidth(0.4)

    ax.set_title("ML Papers with Reported Performance Metrics", loc="left", fontweight="bold", pad=10)

    plt.savefig(output_dir / "ml_metrics_summary_table.png", dpi=300, bbox_inches="tight")
    plt.close()
    print("  [OK] ml_metrics_summary_table.png")


def main():
    jsonl_path = Path("results/ml/raw/ml_scan_records.csv")
    output_dir = Path("results/ml/figures")
    output_dir.mkdir(parents=True, exist_ok=True)

    papers = load_ml_papers(jsonl_path)
    print(f"ML papers: {len(papers)}")

    metrics = collect_algo_metrics(papers)
    print(f"Papers with metrics: R2={len(metrics['R2'])}, MAE={len(metrics['MAE'])}, RMSE={len(metrics['RMSE'])}")
    print()

    print("Generating performance comparison charts...")
    print("=" * 50)
    plot_algo_r2(metrics, output_dir)
    plot_algo_mae_rmse(metrics, output_dir)
    plot_summary_table(papers, output_dir)
    print("=" * 50)
    print("Done!")


if __name__ == "__main__":
    main()
