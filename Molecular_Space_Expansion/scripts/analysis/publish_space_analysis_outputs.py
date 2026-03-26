from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path
from typing import Dict, List


PROJECT_ROOT = Path(__file__).resolve().parents[3]
PROJECT_DIR = PROJECT_ROOT / "Molecular_Space_Expansion"
OUTPUTS_DIR = PROJECT_DIR / "outputs"
RAW_RUNS_DIR = OUTPUTS_DIR / "space_analysis_runs"
ARCHIVE_RUNS_DIR = OUTPUTS_DIR / "archive" / "space_analysis_runs_legacy_layout"
CURATED_DIR = OUTPUTS_DIR / "space_analysis"

GENERAL_DATA_FILES = [
    "analysis_dataset.csv",
    "cross_space_neighbors.csv",
    "cross_space_summary.csv",
    "cross_space_summary.json",
    "dataset_summary.json",
    "expansion_region_suggestions.csv",
    "expansion_region_summary.json",
    "method_summary.json",
]

METHOD_SOURCE_TO_OUTPUT = {
    "ecfp": "ecfp",
    "smiles_lm": "smiles_lm_chemberta_cls",
    "smiles_transformer": "smiles_transformer_pretrained",
}

RUN_LAYOUT = {
    "main_result": {
        "source_run": "pretrained_mhg_ged_main",
        "graph_backend": "MHG-GED",
        "graph_output_dir": "gnn_mhg_ged",
        "selected": True,
    },
    "comparison_graph": {
        "source_run": "pretrained_grover_main",
        "graph_backend": "GROVER",
        "graph_output_dir": "gnn_grover",
        "selected": False,
    },
}

CURATED_README = """# Space Analysis Outputs

This folder is the curated, advisor-facing view of the molecular-space analysis results.

Recommended reading order:

1. `main_result/`
   - Final selected four-representation result.
   - Contains `ECFP`, `ChemBERTa(cls)`, `SMILES Transformer`, and `GNN`.
   - Inside `data/`, the graph branch is named `gnn_mhg_ged` to show that the graph backend is `MHG-GED`.
2. `comparison_graph/`
   - Alternate four-representation result with the same `ECFP` and SMILES branches.
   - Inside `data/`, the graph branch is named `gnn_grover` to show that the graph backend is `GROVER`.
3. `ECFP/`, `Smiles_LLM/`, `GNN/`
   - Method-organized views for reading one representation family at a time.

Why many earlier versions existed:

- `ECFP` changes very little across runs because it is deterministic once the molecule list and Morgan settings stay fixed.
- `chemberta_pooling_mean_ablation/` and `chemberta_pooling_cls_ablation/` were targeted pooling ablations for `ChemBERTa`, not full graph-backend comparison runs.
- `legacy_precomputed_local_mpnn/` kept the earlier fallback graph path before pretrained graph models were connected.

Representation mapping:

- `ECFP/morgan_radius2_2048bits/`
  - Morgan fingerprint baseline.
- `Smiles_LLM/chemberta_cls_pooling/`
  - `ChemBERTa` with `CLS` pooling.
- `Smiles_LLM/chemberta_mean_pooling_ablation/`
  - `ChemBERTa` mean-pooling ablation.
- `Smiles_LLM/smiles_transformer_pretrained/`
  - Pretrained SMILES Transformer control.
- `GNN/local_message_passing_legacy/`
  - Local deterministic fallback graph features.
- `GNN/pretrained_mhg_ged_graph/`
  - Pretrained `MHG-GED` graph embedding.
- `GNN/pretrained_grover_graph/`
  - Pretrained `GROVER` graph embedding.

Folder structure inside each curated result:

- `README.md`
  - Human-readable summary of what the folder means.
- `figures/`
  - Projection PNG files and figure explanations.
- `data/`
  - CSV, JSON, and NPY data artifacts.
  - `*.npy` means a NumPy binary array file, typically an embedding matrix or similarity matrix.
"""


CATEGORY_READMES = {
    "ECFP": """# ECFP

This category contains the structural fingerprint baseline.

Interpretation:

- Representation: Morgan / ECFP fingerprint.
- Similarity: Tanimoto.
- Strength: stable local substructure matching.
- Limitation: it is a baseline, not ground truth for the whole project.
""",
    "Smiles_LLM": """# Smiles_LLM

This category contains sequence-based molecular representations built from SMILES strings.

Interpretation:

- `chemberta_cls_pooling`: `ChemBERTa` with `CLS` pooling.
- `chemberta_mean_pooling_ablation`: same backbone with mean pooling.
- `smiles_transformer_pretrained`: separate pretrained SMILES Transformer control.
""",
    "GNN": """# GNN

This category contains graph-based molecular representations.

Interpretation:

- `local_message_passing_legacy`: local handcrafted fallback graph features.
- `pretrained_mhg_ged_graph`: pretrained `MHG-GED` graph embedding.
- `pretrained_grover_graph`: pretrained `GROVER` graph embedding.
""",
}


METHOD_LAYOUT = [
    {
        "category": "ECFP",
        "name": "morgan_radius2_2048bits",
        "source_run": "pretrained_mhg_ged_main",
        "method": "ecfp",
        "readme": """# Morgan Radius2 2048bits

Source run: `pretrained_mhg_ged_main`

This folder contains the deterministic structural baseline:

- Representation: Morgan fingerprint with `radius=2`, `fpSize=2048`.
- Similarity: Tanimoto.
- Why it changes little across versions: the fingerprint is deterministic for a fixed dataset and fixed parameters.
""",
    },
    {
        "category": "Smiles_LLM",
        "name": "chemberta_cls_pooling",
        "source_run": "pretrained_mhg_ged_main",
        "method": "smiles_lm",
        "readme": """# ChemBERTa CLS Pooling

Source run: `pretrained_mhg_ged_main`

This folder contains the main `ChemBERTa` result:

- Representation: pretrained `ChemBERTa` embedding generated locally on GPU.
- Pooling: `CLS`.
- Role: main SMILES language-model space.
""",
    },
    {
        "category": "Smiles_LLM",
        "name": "chemberta_mean_pooling_ablation",
        "source_run": "chemberta_pooling_mean_ablation",
        "method": "smiles_lm",
        "readme": """# ChemBERTa Mean Pooling Ablation

Source run: `chemberta_pooling_mean_ablation`

This folder keeps the mean-pooling ablation for implementation comparison.
""",
    },
    {
        "category": "Smiles_LLM",
        "name": "smiles_transformer_pretrained",
        "source_run": "pretrained_mhg_ged_main",
        "method": "smiles_transformer",
        "readme": """# SMILES Transformer Pretrained

Source run: `pretrained_mhg_ged_main`

This folder contains the pretrained SMILES Transformer control representation.
""",
    },
    {
        "category": "GNN",
        "name": "local_message_passing_legacy",
        "source_run": "legacy_precomputed_local_mpnn",
        "method": "gnn",
        "readme": """# Local Message Passing Legacy

Source run: `legacy_precomputed_local_mpnn`

This folder contains the older deterministic fallback graph features.

Important distinction:

- This is not a pretrained GNN.
""",
    },
    {
        "category": "GNN",
        "name": "pretrained_mhg_ged_graph",
        "source_run": "pretrained_mhg_ged_main",
        "method": "gnn",
        "readme": """# Pretrained MHG-GED Graph

Source run: `pretrained_mhg_ged_main`

This folder contains the pretrained `MHG-GED` graph representation selected for the final cluster map.
""",
    },
    {
        "category": "GNN",
        "name": "pretrained_grover_graph",
        "source_run": "pretrained_grover_main",
        "method": "gnn",
        "readme": """# Pretrained GROVER Graph

Source run: `pretrained_grover_main`

This folder contains the pretrained `GROVER` graph representation used as the alternate graph comparison.
""",
    },
]


ARCHIVE_README = """# Archive

This folder stores older or raw molecular-space analysis layouts kept for provenance.

Current archived item:

- `space_analysis_runs_legacy_layout/`
  - Original run-oriented output layout used during method development.
"""


RUN_CLUSTER_GUIDANCE = {
    "main_result": """# Cluster Interpretation And Expansion

Run: `pretrained_mhg_ged_main`
Graph backend: `MHG-GED`

This file gives the detailed chemical interpretation of the final selected graph-space clusters.

## Cluster 4

- Core chemistry:
  - Fluorinated cyclic carbonates centered on `fluoroethylene carbonate`, `difluoroethylene carbonate`, and close ring analogs.
- Expansion suggestion:
  - Conservative ring-preserving fluorination changes are the safest moves.

## Cluster 3

- Core chemistry:
  - Broad fluorinated ether-rich solvent basin containing many perfluoroalkyl ethers and hydrofluoroethers.
- Expansion suggestion:
  - Vary ether chain length, asymmetry, and fluorination distribution.

## Cluster 2

- Core chemistry:
  - Small fluorinated ethers, fluorinated acetates, and related bridge motifs.
- Expansion suggestion:
  - Best bridge cluster for moving between ether-like and ester-like motifs.

## Cluster 1

- Core chemistry:
  - Perfluoroaromatic and heteroaromatic additives such as `pentafluorobenzene`, `hexafluorobenzene`, and `pentafluoropyridine`.
- Expansion suggestion:
  - Favor additive-oriented aromatic exploration.

## Cluster 0

- Core chemistry:
  - Bulky aryl-rich additives with `CF3`, phenoxy, or amino substituents.
- Expansion suggestion:
  - Stay in additive space and preserve the rigid aromatic core.

## Noise Cluster -1

- Core chemistry:
  - Sparse or unusual motifs such as highly fluorinated olefins.
- Expansion suggestion:
  - Treat as exploratory only and screen more strictly.
""",
    "comparison_graph": """# Cluster Interpretation And Expansion

Run: `pretrained_grover_main`
Graph backend: `GROVER`

This file gives the detailed chemical interpretation of the alternate graph-space clusters.

## Cluster 0

- Core chemistry:
  - Broad oxygenated fluorinated solvent space with many ethers, carbonates, and related solvent-like motifs.
- Expansion suggestion:
  - Safe high-coverage solvent exploration region, but too broad for the final main map.

## Cluster 1

- Core chemistry:
  - More rigid additive-like space enriched in aromatic ethers and heavier additive scaffolds.
- Expansion suggestion:
  - Favor additive exploration with local aromatic substitutions.

## Noise Cluster -1

- Core chemistry:
  - Rare motifs such as cyclophosphazenes and uncommon cyclic structures.
- Expansion suggestion:
  - Manual review only.
""",
}


METHOD_CLUSTER_GUIDANCE = {
    "morgan_radius2_2048bits": """# Cluster Interpretation And Expansion

Representation: Morgan / ECFP baseline

## Cluster 3

- Largest structural basin.
- Dominated by fluorinated ethers and related low-complexity fluorinated solvent motifs.
- Good conservative expansion region for local substructure edits.

## Cluster 0

- Enriched in fluorinated esters, carbonates, and acetal-like ring motifs.
- This is the clearest ECFP carbonate/ester neighborhood.

## Cluster 1

- Enriched in fluorinated aromatics and aromatic additive-like motifs.
- Useful for additive-oriented aromatic substitution exploration.

## Cluster 2

- Sulfone-rich specialist cluster.
- Captures strongly oxidized sulfur motifs well, but it is small.

## Cluster 4

- Small low-molecular-weight fluorinated solvent neighborhood.
- Contains simple difluoro and short fluoroether motifs.

## Noise Cluster -1

- Under ECFP, structurally atypical small fragments and sparse motifs are left outside dense clusters.
""",
    "smiles_transformer_pretrained": """# Cluster Interpretation And Expansion

Representation: pretrained SMILES Transformer

This is the strongest sequence-model control representation, but it is also the most fragmented.

## Cluster 7

- Highly fluorinated ether-rich solvent cluster.
- Main large SMILES-Transformer solvent island.

## Cluster 6

- Fluorinated esters and carbonates.
- Strong solvent and co-solvent motif cluster.

## Cluster 4

- Cyclic fluorinated carbonate and dioxolone-like motifs.
- Important additive / carbonate optimization island.

## Cluster 3

- Sulfone- and sulfoxide-rich specialist cluster.
- Strongly chemistry-specific and very pure.

## Cluster 2

- Phosphate / phosphonate-like fluorinated additive cluster.
- Additive-oriented specialist island.

## Cluster 1

- Aromatic fluorinated ether and aryl-fluoro motif cluster.
- Captures aromatic sequence patterns well.

## Cluster 0 and Cluster 5

- Small niche high-fluorination or silicon-rich islands.
- Useful for exploratory chemistry, but not dominant electrolyte space.

## Noise Cluster -1

- Nearly half the dataset falls here.
- This is the main reason the method was not chosen as the final global expansion map despite its high heuristic score.
""",
    "pretrained_mhg_ged_graph": RUN_CLUSTER_GUIDANCE["main_result"],
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Publish curated molecular-space analysis outputs.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite the curated space_analysis directory if it already exists.",
    )
    return parser.parse_args()


def ensure_clean_dir(path: Path, force: bool) -> None:
    if path.exists():
        if not force:
            raise FileExistsError(f"{path} already exists; rerun with --force to overwrite it.")
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def copy_path(src: Path, dst: Path) -> None:
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.rstrip() + "\n", encoding="utf-8")


def write_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def write_csv(path: Path, rows: List[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def read_json(path: Path) -> Dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_runs_dir() -> Path:
    if RAW_RUNS_DIR.exists():
        return RAW_RUNS_DIR
    if ARCHIVE_RUNS_DIR.exists():
        return ARCHIVE_RUNS_DIR
    raise FileNotFoundError("Neither raw nor archived run directories were found.")


def load_method_summary_row(run_dir: Path, method: str) -> Dict[str, object]:
    summary = read_json(run_dir / "method_summary.json")
    for row in summary.get("methods", []):
        if isinstance(row, dict) and row.get("name") == method:
            return row
    raise KeyError(f"Could not find method {method} in {run_dir / 'method_summary.json'}")


def load_quality_rows(run_dir: Path, method: str) -> tuple[Dict[str, str], List[Dict[str, str]]]:
    method_quality_path = run_dir / "quality_assessment" / "method_quality_summary.csv"
    cluster_quality_path = run_dir / "quality_assessment" / "cluster_quality_summary.csv"
    if not method_quality_path.exists() or not cluster_quality_path.exists():
        return (
            {
                "method": method,
                "notes": "quality_assessment_not_available_for_this_historical_run",
            },
            [],
        )

    with method_quality_path.open(encoding="utf-8-sig", newline="") as f:
        method_rows = list(csv.DictReader(f))
    with cluster_quality_path.open(encoding="utf-8-sig", newline="") as f:
        cluster_rows = list(csv.DictReader(f))

    method_row = next(row for row in method_rows if row["method"] == method)
    filtered_clusters = [row for row in cluster_rows if row["method"] == method]
    return method_row, filtered_clusters


def copy_method_artifacts(source_method_dir: Path, target_data_dir: Path, target_figures_dir: Path, prefix: str) -> None:
    target_data_dir.mkdir(parents=True, exist_ok=True)
    target_figures_dir.mkdir(parents=True, exist_ok=True)
    for path in source_method_dir.iterdir():
        if path.suffix.lower() == ".png":
            copy_path(path, target_figures_dir / f"{prefix}_projection.png")
        else:
            copy_path(path, target_data_dir / path.name)


def write_run_data_readme(path: Path, graph_dir_name: str) -> None:
    write_text(
        path,
        f"""# Data Folder

This folder stores all non-Markdown data artifacts for this curated run.

Top-level files:

- `analysis_dataset.csv`
  - Standardized molecule table used for the run.
- `dataset_summary.json`
  - Dataset-level counts and preprocessing summary.
- `method_summary.json`
  - Which representations were run, feature dimensions, cluster counts, and notes.
- `cross_space_summary.csv` / `cross_space_summary.json`
  - Cross-representation neighbor overlap and cluster agreement summary.
- `cross_space_neighbors.csv`
  - Molecule-level neighbor overlap across representations.
- `expansion_region_suggestions.csv`
  - Conservative / bridge / exploratory region suggestions.
- `expansion_region_summary.json`
  - Region counts.

Subfolders:

- `quality_assessment/`
  - Method-level and cluster-level quality metrics.
- `ecfp/`
  - Structural fingerprint artifacts.
- `smiles_lm_chemberta_cls/`
  - `ChemBERTa(cls)` artifacts.
- `smiles_transformer_pretrained/`
  - SMILES Transformer artifacts.
- `{graph_dir_name}/`
  - Graph representation artifacts for this run.
""",
    )


def write_method_data_readme(path: Path, method_label: str) -> None:
    write_text(
        path,
        f"""# Data Folder

This folder stores the data artifacts for `{method_label}`.

Common file meanings:

- `analysis_dataset.csv`
  - Standardized molecule table.
- `dataset_summary.json`
  - Dataset-level preprocessing summary.
- `method_context.json`
  - Run source, method summary, and method-level quality summary.
- `cluster_quality_summary.csv`
  - Cluster-level quality metrics for this representation.
- `*_features.npy`
  - NumPy binary array file storing the representation matrix.
- `*_similarity.npy`
  - NumPy binary array file storing the pairwise similarity matrix.
- `*_projection.csv`
  - 2D coordinates, cluster labels, and local density scores.
- `*_cluster_summary.csv`
  - Cluster sizes and dominant family/role metadata.
- `*_neighbors.csv`
  - Nearest-neighbor table.
- `*_representatives.csv`
  - Representative molecules near each cluster center.
""",
    )


def write_figures_readme(path: Path, main_figure_name: str) -> None:
    write_text(
        path,
        f"""# Figures

This folder stores projection PNG files.

- `{main_figure_name}`
  - Main 2D figure highlighted in the README.
- Other `*_projection.png` files
  - 2D projection figures for the other representations.
""",
    )


def write_run_readme(path: Path, run_key: str, graph_backend: str, graph_dir_name: str, selected: bool) -> None:
    if selected:
        text = f"""# Main Result

This is the final selected four-representation result directory.

Representations included:

- `ecfp`
- `smiles_lm_chemberta_cls`
- `smiles_transformer_pretrained`
- `{graph_dir_name}`

Why this directory is the final main result:

- The graph branch uses pretrained `{graph_backend}`.
- This graph space gives the most useful medium-granularity cluster structure for chemical interpretation and downstream expansion planning.
- The directory is called `main_result` because all four representations are included here. The graph backend is specified by the graph subfolder name, not by the directory title.

Read first:

- `method_notes.md`
- `cluster_notes.md`
- `figures/gnn_mhg_ged_projection.png`

## Best Views By Representation Family

### ECFP Best View

![ECFP projection](figures/ecfp_projection.png)

- Morgan fingerprint structural baseline.
- Best read as a conservative local-substructure map with a large ether-rich basin and smaller carbonate / aromatic / sulfone neighborhoods.

### Smiles_LLM Best View

![SMILES Transformer projection](figures/smiles_transformer_pretrained_projection.png)

- Best current sequence-model view.
- Strong narrow chemistry islands, but too fragmented for the final global expansion map.

### GNN Best View

![MHG-GED projection](figures/gnn_mhg_ged_projection.png)

- Final selected graph-space map.
- Best practical medium-granularity cluster structure for downstream expansion planning.
"""
    else:
        text = f"""# Comparison Graph

This is the alternate four-representation comparison directory.

Representations included:

- `ecfp`
- `smiles_lm_chemberta_cls`
- `smiles_transformer_pretrained`
- `{graph_dir_name}`

Why this directory exists:

- It keeps the same non-graph branches as `main_result`.
- The graph branch is replaced by pretrained `{graph_backend}`.
- This makes the graph-backend tradeoff easy to inspect directly.

Read first:

- `method_notes.md`
- `cluster_notes.md`
- `figures/gnn_grover_projection.png`
"""
    write_text(path, text)


def write_method_selection_notes(path: Path, graph_backend: str, selected: bool) -> None:
    graph_section = (
        """## GNN with MHG-GED

- 5 clusters, 33.2% noise, silhouette 0.481, cluster gap 0.399.
- This is the final selected map because it gives chemically interpretable medium-granularity structure:
  cyclic fluorinated carbonates, perfluoroaromatics, bridge motifs, and the broad ether-rich solvent basin separate in a usable way.
"""
        if selected
        else
        """## GNN with GROVER

- 2 clusters, 5.3% noise, silhouette 0.598, but only very coarse partitioning.
- This graph space has excellent coverage, but the chemical map is too collapsed for final expansion planning.
"""
    )

    write_text(
        path,
        f"""# Method Selection And Cluster Notes

All four representations produce cluster outputs under `data/`.

Why the detailed per-cluster chemical writeup is focused on the graph branch:

- The project needed one final operational cluster map for expansion planning.
- The selected operational map is the graph representation, because graph-space clusters were the most chemically interpretable for this dataset.
- The other representations are still valuable and their cluster behavior is summarized below.

## ECFP

- 5 clusters, 24.1% noise, silhouette 0.076.
- Main behavior:
  broad local-topology grouping, especially a large ether-rich basin.
- Interpretation:
  useful structural baseline, but weak geometric separation and not ideal as the sole final map.

## ChemBERTa CLS

- 3 clusters, 26.8% noise, silhouette 0.286.
- Main chemistry captured:
  fluorinated cyclic carbonates separate cleanly, fluorinated aromatics form a compact smaller cluster, and a large mixed solvent basin remains.
- Interpretation:
  a balanced semantic SMILES space, but less resolved than the selected graph map.

## SMILES Transformer

- 8 clusters, 45.4% noise, heuristic overall score 0.595, the highest among the four methods.
- Main chemistry captured:
  high-fluorination ethers, ester/carbonate groups, sulfones, phosphate-like additives, aromatic fluorinated ethers, and several narrow specialist islands.
- Why it was not selected despite the highest score:
  the score is boosted by very pure clustered subsets, but nearly half the dataset is labeled as noise and the space becomes too fragmented for one stable expansion map.
- Interpretation:
  excellent exploratory control representation, but not the best final global cluster map.

{graph_section}

Conclusion:

- `SMILES Transformer` is the strongest exploratory sequence-model control.
- `MHG-GED` is the strongest final expansion-planning representation.
- `GROVER` is the strongest coarse-coverage graph comparison.
""",
    )


def copy_run_bundle(source_runs_dir: Path, run_key: str, spec: Dict[str, object]) -> None:
    source_dir = source_runs_dir / str(spec["source_run"])
    destination_dir = CURATED_DIR / run_key
    data_dir = destination_dir / "data"
    figures_dir = destination_dir / "figures"
    graph_dir_name = str(spec["graph_output_dir"])
    graph_backend = str(spec["graph_backend"])
    selected = bool(spec["selected"])

    destination_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    copy_path(source_dir / "analysis_report.md", destination_dir / "analysis_report.md")
    for filename in GENERAL_DATA_FILES:
        copy_path(source_dir / filename, data_dir / filename)
    copy_path(source_dir / "quality_assessment", data_dir / "quality_assessment")

    method_dir_map = dict(METHOD_SOURCE_TO_OUTPUT)
    method_dir_map["gnn"] = graph_dir_name
    for source_method_name, output_method_name in method_dir_map.items():
        copy_method_artifacts(
            source_dir / source_method_name,
            data_dir / output_method_name,
            figures_dir,
            output_method_name,
        )

    write_run_readme(destination_dir / "README.md", run_key, graph_backend, graph_dir_name, selected)
    write_method_selection_notes(destination_dir / "method_notes.md", graph_backend, selected)
    write_text(destination_dir / "cluster_notes.md", RUN_CLUSTER_GUIDANCE[run_key])
    main_figure_name = "gnn_mhg_ged_projection.png" if selected else "gnn_grover_projection.png"
    write_figures_readme(figures_dir / "README.md", main_figure_name)
    write_run_data_readme(data_dir / "README.md", graph_dir_name)


def copy_method_bundle(source_runs_dir: Path, item: Dict[str, str]) -> None:
    source_run_dir = source_runs_dir / item["source_run"]
    source_method_dir = source_run_dir / item["method"]
    destination_dir = CURATED_DIR / item["category"] / item["name"]
    data_dir = destination_dir / "data"
    figures_dir = destination_dir / "figures"

    destination_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    copy_path(source_run_dir / "analysis_dataset.csv", data_dir / "analysis_dataset.csv")
    copy_path(source_run_dir / "dataset_summary.json", data_dir / "dataset_summary.json")
    method_summary_row = load_method_summary_row(source_run_dir, item["method"])
    method_quality_row, cluster_quality_rows = load_quality_rows(source_run_dir, item["method"])
    write_json(
        data_dir / "method_context.json",
        {
            "source_run": item["source_run"],
            "representation_category": item["category"],
            "method": item["method"],
            "method_summary": method_summary_row,
            "method_quality": method_quality_row,
        },
    )
    write_csv(data_dir / "cluster_quality_summary.csv", cluster_quality_rows)
    copy_method_artifacts(source_method_dir, data_dir, figures_dir, item["name"])
    write_text(destination_dir / "README.md", item["readme"])
    write_method_data_readme(data_dir / "README.md", item["name"])
    write_figures_readme(figures_dir / "README.md", f"{item['name']}_projection.png")
    if item["name"] in METHOD_CLUSTER_GUIDANCE:
        write_text(destination_dir / "cluster_notes.md", METHOD_CLUSTER_GUIDANCE[item["name"]])
    if item["name"] == "pretrained_grover_graph":
        write_text(destination_dir / "cluster_notes.md", RUN_CLUSTER_GUIDANCE["comparison_graph"])


def archive_raw_runs(source_runs_dir: Path) -> None:
    if source_runs_dir != RAW_RUNS_DIR:
        return
    ARCHIVE_RUNS_DIR.parent.mkdir(parents=True, exist_ok=True)
    if ARCHIVE_RUNS_DIR.exists():
        raise FileExistsError(f"{ARCHIVE_RUNS_DIR} already exists; archive move would be ambiguous.")
    shutil.move(str(RAW_RUNS_DIR), str(ARCHIVE_RUNS_DIR))
    write_text(OUTPUTS_DIR / "archive" / "README.md", ARCHIVE_README)


def write_category_readmes() -> None:
    for category, text in CATEGORY_READMES.items():
        write_text(CURATED_DIR / category / "README.md", text)


def main() -> None:
    args = parse_args()
    source_runs_dir = resolve_runs_dir()

    ensure_clean_dir(CURATED_DIR, force=args.force)
    write_text(CURATED_DIR / "README.md", CURATED_README)
    write_category_readmes()

    for run_key, spec in RUN_LAYOUT.items():
        copy_run_bundle(source_runs_dir, run_key, spec)

    for item in METHOD_LAYOUT:
        copy_method_bundle(source_runs_dir, item)

    archive_raw_runs(source_runs_dir)


if __name__ == "__main__":
    main()
