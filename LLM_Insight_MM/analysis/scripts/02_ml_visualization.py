"""
Generate ML method analysis figures.

Run from project root:
    python analysis/scripts/02_ml_visualization.py
"""
import json
from pathlib import Path
from collections import Counter
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np


COLOR_BLUE = "#3B5B92"
COLOR_GREEN = "#2F7F6F"
COLOR_ORANGE = "#C66A32"
COLOR_RED = "#B84A4A"
COLOR_PURPLE = "#6F5FA8"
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


def normalize_methods(counter: dict) -> dict:
    """Merge similar method names (case-insensitive, alias mapping)"""
    alias = {
        "Molecular descriptors": "Molecular descriptors",
        "molecular descriptors": "Molecular descriptors",
        "Graph": "Graph-based",
        "graph": "Graph-based",
        "graph-based": "Graph-based",
        "Graph Neural Network (GNN)": "Graph-based",
        "chemical graphs": "Graph-based",
        "Graph fingerprint": "Graph-based",
        "SMILES": "SMILES-based",
        "SMILES-embedding": "SMILES-based",
        "RandomForest": "Random Forest",
        "Random Forest": "Random Forest",
        "Random forest": "Random Forest",
        "GPR": "Gaussian Process",
        "Gaussian Process Regression": "Gaussian Process",
        "Gaussian Process": "Gaussian Process",
        "Gaussian process regression (kernel-based with Bayesian inference)": "Gaussian Process",
        "ANN": "Neural Network",
        "Artificial Neural Network": "Neural Network",
        "artificial neural network": "Neural Network",
        "Artificial Neural Network (ANN)": "Neural Network",
        "Neural Networks": "Neural Network",
        "neural network": "Neural Network",
        "neural networks": "Neural Network",
        "Deep Neural Network": "DNN",
        "Deep Neural Networks": "DNN",
        "DNN": "DNN",
        "SVM": "SVM/SVR",
        "SVR": "SVM/SVR",
        "Support vector machine": "SVM/SVR",
        "Support Vector Machine (SVM)": "SVM/SVR",
        "support vector machines": "SVM/SVR",
        "Bayesian Optimization": "Bayesian Optimization",
        "Bayesian optimization": "Bayesian Optimization",
        "KNN": "kNN",
        "kNN": "kNN",
        "GNN": "GNN",
        "GCN": "GNN",
        "CGCNN": "GNN",
        "Equivariant Graph Neural Network": "GNN",
        "Graph Convolutional Neural Networks": "GNN",
        "KRR": "KRR",
        "Kernel-based ML model": "KRR",
        "Deep Learning": "Deep Learning",
        "Reinforcement Learning": "Reinforcement Learning",
        "reinforcement learning": "Reinforcement Learning",
        "ECFP": "ECFP/Fingerprints",
        "molecular fingerprints": "ECFP/Fingerprints",
        "MACCS keys": "ECFP/Fingerprints",
        "Daylight fingerprints": "ECFP/Fingerprints",
        "SOAP": "SOAP",
        "Turbo SOAP": "SOAP",
        "Double SOAP": "SOAP",
        "Double Turbo SOAP": "SOAP",
        "crystal structure descriptors": "Crystal descriptors",
        "crystal structure": "Crystal descriptors",
        "Crystal structure": "Crystal descriptors",
    }
    merged = Counter()
    for k, v in counter.items():
        key = alias.get(k, k)
        merged[key] += v
    return dict(merged.most_common())


def plot_algorithms(stats: dict, output_dir: Path):
    """Top ML algorithms bar chart"""
    data = normalize_methods(stats["algorithms"])
    top = dict(list(data.items())[:12])

    fig, ax = plt.subplots(figsize=(7.2, 4.8), constrained_layout=True)
    values = list(reversed(top.values()))
    labels = list(reversed(top.keys()))
    colors = plt.cm.Blues(np.linspace(0.48, 0.82, len(top)))
    bars = ax.barh(labels, values, color=colors, edgecolor="white", linewidth=0.7)
    ax.set_xlabel("Number of papers")
    ax.set_title("ML Algorithms in Electrolyte Research", loc="left", fontweight="bold", pad=8)
    ax.xaxis.set_major_locator(ticker.MaxNLocator(integer=True))
    ax.grid(axis="x", color="#D7DCE2", linewidth=0.6, alpha=0.8)
    ax.set_axisbelow(True)

    for bar in bars:
        width = bar.get_width()
        ax.text(width + 0.18, bar.get_y() + bar.get_height() / 2, f"{int(width)}", va="center", fontsize=8.8)

    plt.savefig(output_dir / "ml_algorithms_top12.png", dpi=300, bbox_inches="tight")
    plt.close()
    print("  [OK] ml_algorithms_top12.png")


def plot_featurization(stats: dict, output_dir: Path):
    """Top featurization methods"""
    data = normalize_methods(stats["featurization"])
    top = dict(list(data.items())[:10])

    fig, ax = plt.subplots(figsize=(7.2, 4.7), constrained_layout=True)
    colors = plt.cm.Greens(np.linspace(0.48, 0.82, len(top)))
    bars = ax.barh(list(reversed(top.keys())), list(reversed(top.values())), color=colors, edgecolor="white", linewidth=0.7)
    ax.set_xlabel("Number of papers")
    ax.set_title("Featurization Methods in Electrolyte ML", loc="left", fontweight="bold", pad=8)
    ax.xaxis.set_major_locator(ticker.MaxNLocator(integer=True))
    ax.grid(axis="x", color="#D7DCE2", linewidth=0.6, alpha=0.8)
    ax.set_axisbelow(True)

    for bar in bars:
        width = bar.get_width()
        ax.text(width + 0.12, bar.get_y() + bar.get_height() / 2, f"{int(width)}", va="center", fontsize=8.8)

    plt.savefig(output_dir / "ml_featurization_top10.png", dpi=300, bbox_inches="tight")
    plt.close()
    print("  [OK] ml_featurization_top10.png")


def plot_targets(stats: dict, output_dir: Path):
    """Top target properties"""
    data = normalize_methods(stats["targets"])
    top = dict(list(data.items())[:12])

    fig, ax = plt.subplots(figsize=(7.2, 4.8), constrained_layout=True)
    colors = plt.cm.Oranges(np.linspace(0.48, 0.82, len(top)))
    bars = ax.barh(list(reversed(top.keys())), list(reversed(top.values())), color=colors, edgecolor="white", linewidth=0.7)
    ax.set_xlabel("Number of papers")
    ax.set_title("Target Properties in Electrolyte ML", loc="left", fontweight="bold", pad=8)
    ax.xaxis.set_major_locator(ticker.MaxNLocator(integer=True))
    ax.grid(axis="x", color="#D7DCE2", linewidth=0.6, alpha=0.8)
    ax.set_axisbelow(True)

    for bar in bars:
        width = bar.get_width()
        ax.text(width + 0.12, bar.get_y() + bar.get_height() / 2, f"{int(width)}", va="center", fontsize=8.8)

    plt.savefig(output_dir / "ml_targets_top12.png", dpi=300, bbox_inches="tight")
    plt.close()
    print("  [OK] ml_targets_top12.png")


def plot_task_types(stats: dict, output_dir: Path):
    """Task type pie chart"""
    data = stats["task_types"]
    labels = list(data.keys())
    sizes = list(data.values())
    colors = [COLOR_BLUE, COLOR_GREEN, COLOR_ORANGE, COLOR_PURPLE, COLOR_GRAY]

    fig, ax = plt.subplots(figsize=(5.8, 5.2), constrained_layout=True)
    wedges, texts, autotexts = ax.pie(
        sizes,
        autopct="%1.0f%%",
        colors=colors[:len(labels)],
        startangle=90,
        wedgeprops={"linewidth": 0.8, "edgecolor": "white"},
        pctdistance=0.74,
        textprops={"fontsize": 9.5},
    )
    ax.legend(wedges, labels, loc="center left", bbox_to_anchor=(0.94, 0.5), frameon=False)
    ax.set_title("ML Task Type Distribution", loc="left", fontweight="bold", pad=8)
    for autotext in autotexts:
        autotext.set_fontsize(9)
        autotext.set_fontweight("bold")
    plt.savefig(output_dir / "ml_task_types_pie.png", dpi=300, bbox_inches="tight")
    plt.close()
    print("  [OK] ml_task_types_pie.png")


def plot_year_trend(stats: dict, output_dir: Path):
    """Papers by year"""
    data = stats["papers_by_year"]
    years = [int(y) for y in sorted(data.keys())]
    counts = [data[str(y)] for y in years]

    fig, ax = plt.subplots(figsize=(7.2, 4.1), constrained_layout=True)
    ax.bar(years, counts, color=COLOR_BLUE, width=0.62, alpha=0.92)
    ax.plot(years, counts, "o-", color=COLOR_RED, linewidth=1.6, markersize=4.8)
    ax.set_xlabel("Year")
    ax.set_ylabel("Number of ML papers")
    ax.set_title("ML for Electrolyte Research: Temporal Trend", loc="left", fontweight="bold", pad=8)
    ax.yaxis.set_major_locator(ticker.MaxNLocator(integer=True))
    ax.set_xticks(years)
    ax.tick_params(axis="x", rotation=35)
    ax.grid(axis="y", color="#D7DCE2", linewidth=0.6, alpha=0.8)
    ax.set_axisbelow(True)

    plt.savefig(output_dir / "ml_year_trend.png", dpi=300, bbox_inches="tight")
    plt.close()
    print("  [OK] ml_year_trend.png")


def main():
    stats_path = Path("results/ml/processed/ml_summary.json")
    output_dir = Path("results/ml/figures")
    output_dir.mkdir(parents=True, exist_ok=True)

    with stats_path.open("r", encoding="utf-8") as f:
        stats = json.load(f)

    print("Generating ML Benchmark Visualizations...")
    print("=" * 50)

    plot_algorithms(stats, output_dir)
    plot_featurization(stats, output_dir)
    plot_targets(stats, output_dir)
    plot_task_types(stats, output_dir)
    plot_year_trend(stats, output_dir)

    print("=" * 50)
    print(f"All figures saved to: {output_dir}")


if __name__ == "__main__":
    main()
