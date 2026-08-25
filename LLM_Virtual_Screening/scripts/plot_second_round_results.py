"""Plot Prompt-space coverage and cross-round consensus structures."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from rdkit import Chem
from rdkit.Chem import Draw


ROOT = Path(__file__).resolve().parents[2]
PROMPTS = ("P1", "P2", "P3", "P4")
COLORS = {"P1": "#4C78A8", "P2": "#59A14F", "P3": "#E59D36", "P4": "#9C78B2"}


mpl.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans", "sans-serif"],
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
        "font.size": 7,
        "axes.linewidth": 0.7,
        "axes.spines.right": False,
        "axes.spines.top": False,
        "legend.frameon": False,
    }
)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_figure(fig: plt.Figure, base: Path, master_dir: Path | None = None) -> None:
    base.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(base.with_suffix(".png"), dpi=300, bbox_inches="tight", facecolor="white")
    svg_path = base.with_suffix(".svg")
    fig.savefig(svg_path, bbox_inches="tight", facecolor="white")
    svg = svg_path.read_text(encoding="utf-8")
    svg_path.write_text("\n".join(line.rstrip() for line in svg.splitlines()) + "\n", encoding="utf-8", newline="\n")
    fig.savefig(base.with_suffix(".pdf"), bbox_inches="tight", facecolor="white")
    if master_dir is not None:
        master_dir.mkdir(parents=True, exist_ok=True)
        fig.savefig(master_dir / f"{base.name}.tiff", dpi=600, bbox_inches="tight", facecolor="white")


def load_background(runtime: Path, cards: dict[str, dict], source_out: Path) -> list[dict]:
    batch = read_jsonl(runtime / "LLM_Virtual_Screening/data/prompt_batches/rebuilt_20260822/li_full_v6_dryrun_20260615.jsonl")
    ids = [row["candidate_id"] for row in batch]
    if len(ids) != 21_131 or len(set(ids)) != 21_131:
        raise ValueError("formal candidate-space coverage mismatch")
    rows = [
        {
            "candidate_id": candidate_id,
            "analysis_id": cards[candidate_id]["analysis_id"],
            "x": cards[candidate_id]["x"],
            "y": cards[candidate_id]["y"],
            "cluster_label": cards[candidate_id]["cluster_label"],
            "electrolyte_family": cards[candidate_id]["electrolyte_family"],
        }
        for candidate_id in ids
    ]
    write_csv(source_out, rows, list(rows[0]))
    return rows


def plot_prompt_space(background: list[dict], unions: list[dict], membership: list[dict], output: Path, master_dir: Path | None) -> None:
    x = np.array([float(row["x"]) for row in background])
    y = np.array([float(row["y"]) for row in background])
    fig = plt.figure(figsize=(7.2, 5.0), constrained_layout=True)
    grid = fig.add_gridspec(2, 3, width_ratios=[1, 1, 1.15])
    axes = [fig.add_subplot(grid[0, 0]), fig.add_subplot(grid[0, 1]), fig.add_subplot(grid[1, 0]), fig.add_subplot(grid[1, 1])]
    for ax, prompt in zip(axes, PROMPTS, strict=True):
        rows = [row for row in unions if row["prompt"] == prompt]
        consensus = [row for row in rows if int(row["model_support"]) >= 3]
        ax.scatter(x, y, s=1.2, color="#C8CFCC", alpha=0.32, linewidths=0, rasterized=True)
        ax.scatter([float(r["x"]) for r in rows], [float(r["y"]) for r in rows], s=14, color=COLORS[prompt], alpha=0.78, linewidths=0)
        ax.scatter([float(r["x"]) for r in consensus], [float(r["y"]) for r in consensus], s=34, facecolors="none", edgecolors="#172B24", linewidths=0.9)
        ax.set_title(f"{prompt}  union={len(rows)}, ≥3/5={len(consensus)}", loc="left", fontweight="bold")
        ax.set_xlim(x.min() - 0.2, x.max() + 0.2)
        ax.set_ylim(y.min() - 0.2, y.max() + 0.2)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_xlabel("Molecular-space x")
        ax.set_ylabel("Molecular-space y")

    count_ax = fig.add_subplot(grid[0, 2])
    union_counts = [sum(row["prompt"] == p for row in unions) for p in PROMPTS]
    consensus_counts = [sum(row["prompt"] == p and int(row["model_support"]) >= 3 for row in unions) for p in PROMPTS]
    positions = np.arange(4)
    count_ax.bar(positions - 0.17, union_counts, width=0.34, color=[COLORS[p] for p in PROMPTS], alpha=0.72, label="Top20 union")
    count_ax.bar(positions + 0.17, consensus_counts, width=0.34, color="#203D33", alpha=0.9, label="≥3/5 Consensus")
    count_ax.set_xticks(positions, PROMPTS)
    count_ax.set_ylabel("Molecules")
    count_ax.set_title("Selection-set size", loc="left", fontweight="bold")
    count_ax.legend(fontsize=6)
    for i, (u, c) in enumerate(zip(union_counts, consensus_counts, strict=True)):
        count_ax.text(i - 0.17, u + 1.5, str(u), ha="center", fontsize=6)
        count_ax.text(i + 0.17, c + 1.5, str(c), ha="center", fontsize=6)

    heat_ax = fig.add_subplot(grid[1, 2])
    ordered = sorted(membership, key=lambda row: (-sum(int(row[f"{p}_votes"]) for p in PROMPTS), row["candidate_id"]))
    matrix = np.array([[int(row[f"{p}_votes"]) for p in PROMPTS] for row in ordered])
    image = heat_ax.imshow(matrix, cmap="YlGn", vmin=0, vmax=5, aspect="auto")
    heat_ax.set_xticks(range(4), PROMPTS)
    heat_ax.set_yticks(range(len(ordered)), [row["candidate_id"].replace("VS_", "") for row in ordered], fontsize=5.2)
    heat_ax.set_title("Consensus membership (votes)", loc="left", fontweight="bold")
    for i in range(matrix.shape[0]):
        for j in range(4):
            heat_ax.text(j, i, str(matrix[i, j]), ha="center", va="center", fontsize=5, color="#173C33" if matrix[i, j] < 4 else "white")
    fig.colorbar(image, ax=heat_ax, fraction=0.045, pad=0.03, label="Model votes")
    fig.suptitle("Prompt context changes the molecular regions and candidates prioritized by five models", fontsize=9, fontweight="bold")
    save_figure(fig, output / "prompt_space_and_consensus", master_dir)
    plt.close(fig)


def plot_cross_round_structures(rows: list[dict], output: Path, master_dir: Path | None) -> None:
    colors = {
        "retained_first_to_p4": "#2E7D5B",
        "first_round_only": "#7B8FA1",
        "new_in_p4": "#D47A2A",
        "other_second_round_prompt_consensus": "#8A6FA8",
    }
    order = {"retained_first_to_p4": 0, "new_in_p4": 1, "first_round_only": 2, "other_second_round_prompt_consensus": 3}
    rows = sorted(rows, key=lambda row: (order[row["first_to_p4_status"]], row["candidate_id"]))
    columns = 3
    figure_rows = int(np.ceil(len(rows) / columns))
    fig, axes = plt.subplots(figure_rows, columns, figsize=(7.2, 1.65 * figure_rows))
    axes = np.atleast_1d(axes).ravel()
    for ax, row in zip(axes, rows, strict=False):
        molecule = Chem.MolFromSmiles(row["smiles_canonical"])
        if molecule is None:
            raise ValueError(f"invalid SMILES: {row['candidate_id']}")
        image = Draw.MolToImage(molecule, size=(320, 220))
        ax.imshow(image)
        first = int(row["first_round_votes"])
        prompt_votes = "/".join(row[f"{p}_votes"] for p in PROMPTS)
        blind = f" | {row['first_round_blind_id']}" if row["first_round_blind_id"] else ""
        ax.set_title(f"{row['candidate_id']}{blind}\nR1={first}; P1–P4={prompt_votes}", fontsize=6.2, loc="left")
        for spine in ax.spines.values():
            spine.set_visible(True)
            spine.set_color(colors[row["first_to_p4_status"]])
            spine.set_linewidth(2)
        ax.set_xticks([])
        ax.set_yticks([])
    for ax in axes[len(rows):]:
        ax.axis("off")
    display = {
        "retained_first_to_p4": "Retained First to P4",
        "first_round_only": "First Round Only",
        "new_in_p4": "New in P4",
        "other_second_round_prompt_consensus": "Other Second-Round Prompt Consensus",
    }
    handles = [plt.Line2D([0], [0], color=color, lw=3, label=display[label]) for label, color in colors.items()]
    fig.legend(handles=handles, loc="lower center", ncol=2, fontsize=6, bbox_to_anchor=(0.5, 0.0))
    fig.suptitle("First-round and second-round ≥3/5 consensus union", fontsize=9, fontweight="bold")
    fig.subplots_adjust(top=0.95, bottom=0.06, hspace=0.28, wspace=0.08)
    save_figure(fig, output / "cross_round_consensus_structures", master_dir)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--analysis-dir", type=Path, default=ROOT / "LLM_Virtual_Screening/results/second_round")
    parser.add_argument("--local-master-dir", type=Path)
    args = parser.parse_args()
    runtime = args.runtime_root.resolve()
    analysis = args.analysis_dir.resolve()
    figure_dir = analysis / "figures"
    source_dir = figure_dir / "source_data"
    cards = {row["candidate_id"]: row for row in read_jsonl(runtime / "LLM_Virtual_Screening/data/candidate_pool/rebuilt_20260822/candidate_cards_v004.jsonl")}
    background = load_background(runtime, cards, source_dir / "formal_candidate_space.csv")
    unions = read_csv(analysis / "consensus/prompt_top20_union.csv")
    membership = read_csv(analysis / "comparisons/prompt_consensus_membership.csv")
    cross_round = read_csv(analysis / "comparisons/cross_round_consensus.csv")
    master_dir = args.local_master_dir.resolve() if args.local_master_dir else None
    plot_prompt_space(background, unions, membership, figure_dir, master_dir)
    plot_cross_round_structures(cross_round, figure_dir, master_dir)
    names = [
        "prompt_space_and_consensus.png", "prompt_space_and_consensus.svg", "prompt_space_and_consensus.pdf",
        "cross_round_consensus_structures.png", "cross_round_consensus_structures.svg", "cross_round_consensus_structures.pdf",
        "source_data/formal_candidate_space.csv",
    ]
    manifest = {
        "schema_version": "second_round_figures_v1",
        "formal_background": len(background),
        "prompt_union_rows": len(unions),
        "cross_round_structures": len(cross_round),
        "artifacts": [{"path": name, "sha256": sha256(figure_dir / name)} for name in names],
    }
    (figure_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    if master_dir is not None:
        local = {"schema_version": "second_round_figure_masters_v1", "artifacts": [{"path": f"{name}.tiff", "sha256": sha256(master_dir / f"{name}.tiff")} for name in ("prompt_space_and_consensus", "cross_round_consensus_structures")]}
        (master_dir / "manifest.json").write_text(json.dumps(local, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"formal_background": len(background), "prompt_union_rows": len(unions), "cross_round_structures": len(cross_round)}))


if __name__ == "__main__":
    main()
