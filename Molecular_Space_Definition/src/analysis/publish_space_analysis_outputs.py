from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path
from typing import Dict, List


PROJECT_ROOT = Path(__file__).resolve().parents[3]
PROJECT_DIR = PROJECT_ROOT / "Molecular_Space_Definition"
OUTPUTS_DIR = PROJECT_DIR / "outputs"
RAW_RUNS_DIR = OUTPUTS_DIR / "space_analysis_runs"
ARCHIVE_RUNS_DIR = OUTPUTS_DIR / "archive" / "space_analysis_runs_legacy_layout"
CURATED_DIR = OUTPUTS_DIR / "space_analysis"

SELECTED_BEST_DIR = "selected_best_methods"
SELECTED_BEST_SOURCE_RUN = "pretrained_grover_main"

CURATED_README = """# Space Analysis Outputs

This folder is the final cleaned result layout for reading the molecular-space analysis.

Recommended reading order:

1. `selected_best_methods/`
   - The main folder for reading results.
   - Contains the best method from each representation family:
     `ECFP`, `SMILES Transformer`, and `GROVER`.
   - Also contains the easiest-to-find score summary under `data/quality_assessment/`.
2. `ECFP/`
   - All maintained fingerprint-space results.
3. `Smiles_LLM/`
   - All maintained SMILES-sequence-space results.
4. `GNN/`
   - All maintained graph-space results.

Current reading of the methods:

- `ECFP`
  - Stable structural baseline.
- `ChemBERTa(cls)`
  - Coarse but very stable semantic SMILES space.
- `SMILES Transformer`
  - Best fine-grained overall chemistry partition after cluster refinement.
- `GROVER`
  - Best graph-based partition after cluster refinement.
- `MHG-GED`
  - Useful coarse graph comparison with stronger basin structure but lower resolution.

Where the scores are:

- `selected_best_methods/data/quality_assessment/method_quality_summary.csv`
  - compact method-level score table
- `selected_best_methods/data/quality_assessment/README.md`
  - explanation of score meanings
"""


CATEGORY_READMES = {
    "ECFP": """# ECFP

Structural fingerprint baseline.

- Representation: Morgan / ECFP fingerprint.
- Similarity: Tanimoto.
- Best use: conservative structural neighborhood control.
""",
    "Smiles_LLM": """# Smiles_LLM

Sequence-based molecular representations built from SMILES strings.

- `chemberta_cls_pooling`: `ChemBERTa` with `CLS` pooling.
- `smiles_transformer_pretrained`: best fine-grained sequence-model space.
""",
    "GNN": """# GNN

Graph-based molecular representations.

- `pretrained_grover_graph`: best graph-space partition in the current project.
- `pretrained_mhg_ged_graph`: coarser graph comparison run.
""",
}


METHOD_LAYOUT = [
    {
        "category": "ECFP",
        "name": "morgan_radius2_2048bits",
        "source_run": "pretrained_grover_main",
        "method": "ecfp",
        "readme": """# Morgan Radius2 2048bits

- Representation: Morgan fingerprint with `radius=2`, `fpSize=2048`.
- Similarity: Tanimoto.
- Interpretation: conservative local-substructure map.
""",
    },
    {
        "category": "Smiles_LLM",
        "name": "chemberta_cls_pooling",
        "source_run": "pretrained_grover_main",
        "method": "smiles_lm",
        "readme": """# ChemBERTa CLS Pooling

- Representation: pretrained `ChemBERTa` embedding generated locally on GPU.
- Pooling: `CLS`.
- Interpretation: stable coarse semantic SMILES space.
""",
    },
    {
        "category": "Smiles_LLM",
        "name": "smiles_transformer_pretrained",
        "source_run": "pretrained_grover_main",
        "method": "smiles_transformer",
        "readme": """# SMILES Transformer Pretrained

Best fine-grained sequence-model result after cluster refinement.
""",
    },
    {
        "category": "GNN",
        "name": "pretrained_mhg_ged_graph",
        "source_run": "pretrained_mhg_ged_main",
        "method": "gnn",
        "readme": """# Pretrained MHG-GED Graph

Coarser graph comparison using pretrained `MHG-GED`.
""",
    },
    {
        "category": "GNN",
        "name": "pretrained_grover_graph",
        "source_run": "pretrained_grover_main",
        "method": "gnn",
        "readme": """# Pretrained GROVER Graph

Best graph-space partition in the current project using pretrained `GROVER`.
""",
    },
]


SELECTED_METHOD_LAYOUT = [
    {
        "family": "ECFP",
        "display_name": "Morgan radius2 2048bits",
        "source_run": "pretrained_grover_main",
        "method": "ecfp",
        "output_name": "ecfp",
        "reason": "Best fingerprint baseline for conservative structural neighborhoods.",
        "cluster_guide_key": "morgan_radius2_2048bits",
    },
    {
        "family": "Smiles_LLM",
        "display_name": "SMILES Transformer pretrained",
        "source_run": "pretrained_grover_main",
        "method": "smiles_transformer",
        "output_name": "smiles_transformer_pretrained",
        "reason": "Best fine-grained overall chemistry partition after cluster refinement.",
        "cluster_guide_key": "smiles_transformer_pretrained",
    },
    {
        "family": "GNN",
        "display_name": "GROVER pretrained graph",
        "source_run": "pretrained_grover_main",
        "method": "gnn",
        "output_name": "gnn_grover",
        "reason": "Best graph-based partition in the current project.",
        "cluster_guide_key": "pretrained_grover_graph",
    },
]


ARCHIVE_README = """# Archive

This folder stores older or raw molecular-space analysis layouts kept for provenance.

Current archived item:

- `space_analysis_runs_legacy_layout/`
  - Original run-oriented output layout used during method development.
"""


METHOD_CLUSTER_GUIDANCE = {
    "morgan_radius2_2048bits": """# Cluster Interpretation And Expansion

Representation: Morgan / ECFP baseline

## Cluster 0

- Aromatic fluorinated motifs centered on difluorobenzenes, hexafluorobenzene, and related aryl structures.
- Best interpreted as the aromatic additive neighborhood.

## Cluster 1

- Largest structural basin of small fluorinated hydrocarbons, ethers, and other low-complexity fluorinated solvents.
- Good conservative region for local substructure edits around small solvent motifs.

## Cluster 2

- Rigid perfluorocyclic and other dense high-fluorination ring systems.
- Specialist high-F cyclic neighborhood.

## Cluster 3

- Fluorinated cyclic carbonate and ester motifs.
- Most useful ECFP cluster for carbonate/additive comparisons.

## Cluster 4

- Small oxygenated rings and acetal-like motifs such as fluorinated tetrahydrofuran analogs.
- Bridge region between simple ether and cyclic-oxygen solvent scaffolds.

## Noise Cluster -1

- Sparse atypical structures.
- Treat as exploratory only.
""",
    "smiles_transformer_pretrained": """# Cluster Interpretation And Expansion

Representation: pretrained SMILES Transformer

This is the strongest fine-grained overall representation after cluster refinement.

## Cluster 0

- Fluorinated aryl ethers and aromatic `CF3` motifs.
- Best additive-oriented aromatic region in the sequence-model space.

## Cluster 1

- Fluorinated phosphate and phosphite additives.
- Strong specialist additive island with high internal coherence.

## Cluster 2

- Fluorinated cyclic carbonates and dioxolane-derived ring systems.
- Best conservative additive region for carbonate-focused expansion.

## Cluster 3

- Sulfone and sulfonimide salt-like chemistry.
- Treat as additive or salt space, not bulk-solvent space.

## Cluster 4

- Very small lightly fluorinated ethers and alcohol-like motifs.
- Light-solvent bridge region.

## Cluster 5

- Compact perfluoroalkyl esters and related high-F carbonates.
- Good high-fluorination ester specialist island.

## Cluster 6

- Trifluoroacetate and short fluorinated ester/carbonate motifs.
- Broad ester-like solvent/additive bridge cluster.

## Cluster 7

- Small hydrofluoroethers and related low-mass fluorinated solvents.
- Useful solvent-focused expansion region.

## Cluster 8

- Long-chain heavily fluorinated ethers and related high-F oxygenated motifs.
- Good region for high-fluorination co-solvent exploration.

## Cluster 9

- Branched and medium-sized fluorinated ether solvents, including hexafluoroisopropyl-like motifs.
- Strong solvent cluster with moderate-to-high fluorination.

## Noise Cluster -1

- Remaining mixed low-confidence molecules.
- Keep for exploratory review only.
""",
    "pretrained_mhg_ged_graph": """# Cluster Interpretation And Expansion

Representation: pretrained MHG-GED graph embedding

## Cluster 0

- Compact high-fluorination cyclic and rigid motifs.
- Conservative specialist region.

## Cluster 1

- Broad fluorinated solvent basin dominated by ethers and mixed small solvent motifs.
- High coverage but chemically too coarse for the strongest final graph map.

## Cluster 2

- Bulky aromatic `CF3`-rich additives and nitrile-bearing aryl motifs.
- Additive-oriented aromatic region.

## Cluster 3

- Perfluoroaromatic specialist cluster.
- Best MHG-GED cluster for aromatic additive exploration.

## Noise Cluster -1

- Single low-confidence outlier.
""",
    "pretrained_grover_graph": """# Cluster Interpretation And Expansion

Representation: pretrained GROVER graph embedding

## Cluster 0

- Aromatic fluorinated ethers and aryl `CF3` additives.

## Cluster 1

- Fluorinated cyclic carbonates and dioxolane carbonates.

## Cluster 2

- Compact perfluoroalkyl esters.

## Cluster 3

- Heavily fluorinated long-chain ethers.

## Cluster 4

- Short hydrofluoroethyl and halofluoro ethers.

## Cluster 5

- Short fluorinated esters and carbonates.

## Cluster 6

- Very small fluorinated ethers and hydrofluorocarbon-like solvents.

## Cluster 7

- Sulfone and imide-salt specialist cluster.

## Cluster 8

- Phosphonate and glycol-ether bridge chemistry.

## Cluster 9

- Lightly fluorinated ether motifs.

## Cluster 10

- High-fluorination specialist additives and mixed heteroatom-rich motifs.

## Noise Cluster -1

- Mixed low-confidence molecules.
""",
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


def load_quality_tables(run_dir: Path) -> tuple[List[Dict[str, str]], List[Dict[str, str]], Dict[str, object] | None]:
    method_quality_path = run_dir / "quality_assessment" / "method_quality_summary.csv"
    cluster_quality_path = run_dir / "quality_assessment" / "cluster_quality_summary.csv"
    method_quality_json_path = run_dir / "quality_assessment" / "method_quality_summary.json"
    if not method_quality_path.exists() or not cluster_quality_path.exists():
        return [], [], None

    with method_quality_path.open(encoding="utf-8-sig", newline="") as f:
        method_rows = list(csv.DictReader(f))
    with cluster_quality_path.open(encoding="utf-8-sig", newline="") as f:
        cluster_rows = list(csv.DictReader(f))
    payload = read_json(method_quality_json_path) if method_quality_json_path.exists() else None
    return method_rows, cluster_rows, payload


def copy_method_artifacts(source_method_dir: Path, target_data_dir: Path, target_figures_dir: Path, prefix: str) -> None:
    target_data_dir.mkdir(parents=True, exist_ok=True)
    target_figures_dir.mkdir(parents=True, exist_ok=True)
    for path in source_method_dir.iterdir():
        if path.suffix.lower() == ".png":
            copy_path(path, target_figures_dir / f"{prefix}_projection.png")
        else:
            copy_path(path, target_data_dir / path.name)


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
- `*_cluster_assignment_summary.csv`
  - Cluster sizes plus core / border / noise assignment counts.
- `*_features.npy`
  - NumPy binary array file storing the representation matrix.
- `*_similarity.npy`
  - NumPy binary array file storing the pairwise similarity matrix.
- `*_projection.csv`
  - 2D coordinates, final cluster labels, assignment stage, confidence, and local density scores.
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


def write_quality_assessment_readme(path: Path) -> None:
    write_text(
        path,
        """# Quality Assessment

This folder stores quantitative summaries of clustering quality.

Main files:

- `method_quality_summary.csv`
  - Method-level score table.
- `method_quality_summary.json`
  - Same information in JSON form.
- `cluster_quality_summary.csv`
  - Cluster-level purity, size, and summary statistics.

How to read the two scores:

- `candidate_score`
  - Written inside the `notes` field.
  - Used during clustering to choose the best HDBSCAN parameter setting for one method.
  - It balances:
    coverage, silhouette, cluster-separation gap, cluster-size balance, and preferred cluster-count range.
- `heuristic_overall_score`
  - Final cross-method comparison score.
  - It averages normalized method-level metrics:
    coverage, purity, label alignment, separation, silhouette, balance, and granularity.

Important note:

- These scores are summary heuristics, not absolute scientific truth.
- They are used to support interpretation, not replace chemical reading of the clusters.
""",
    )


def write_selected_best_readme(path: Path) -> None:
    write_text(
        path,
        """# Selected Best Methods

This folder is the main reading entry for the final result.

It contains one selected method from each representation family:

- `ECFP`
  - `ecfp/`
- `Smiles_LLM`
  - `smiles_transformer_pretrained/`
- `GNN`
  - `gnn_grover/`

Why these three were selected:

- `ECFP`
  - Best structural baseline.
- `SMILES Transformer`
  - Best fine-grained overall chemistry partition.
- `GROVER`
  - Best graph-based partition.

Read first:

- `method_selection_summary.md`
- `cluster_interpretation_and_expansion.md`
- `figures/ecfp_projection.png`
- `figures/smiles_transformer_pretrained_projection.png`
- `figures/gnn_grover_projection.png`
""",
    )


def write_selected_best_summary(path: Path) -> None:
    write_text(
        path,
        """# Method Selection Summary

This folder keeps only the best method from each representation family.

## ECFP

- Selected method:
  `Morgan radius2 2048bits`
- Why selected:
  strongest structural baseline for conservative local-substructure neighborhoods.
- Current `heuristic_overall_score`:
  about `0.348`

## Smiles_LLM

- Selected method:
  `SMILES Transformer pretrained`
- Why selected:
  strongest fine-grained overall chemistry map after cluster refinement, with clear separation of aromatic fluorinated motifs, cyclic carbonates, sulfone or imide motifs, phosphate-like additives, and several ether subfamilies.
- Current `heuristic_overall_score`:
  about `0.774`

## GNN

- Selected method:
  `GROVER pretrained graph`
- Why selected:
  strongest graph-based partition, with useful separation of aromatic additives, cyclic carbonates, perfluoro esters, multiple ether subfamilies, salt-like sulfone motifs, and bridge chemistry.
- Current `heuristic_overall_score`:
  about `0.633`

Overall reading:

- `ECFP` is the structural control.
- `SMILES Transformer` is the strongest overall fine-grained map.
- `GROVER` is the strongest graph-space corroboration.
- `ChemBERTa(cls)` and `MHG-GED` remain available in their family folders as stable coarse semantic control and coarser graph comparison.

Where the scores are stored:

- `data/quality_assessment/method_quality_summary.csv`

What the scores mean:

- `candidate_score`
  - internal score used to pick the best clustering parameter setting inside one method.
- `heuristic_overall_score`
  - final normalized comparison score across methods.
""",
    )


def write_selected_best_cluster_notes(path: Path) -> None:
    write_text(
        path,
        """# Cluster Interpretation And Expansion

This file gives the concise reading of the three selected best methods.

## ECFP

- Main meaning:
  conservative structural neighborhoods.
- Most important clusters:
  aromatic fluorinated motifs; cyclic carbonate or ester motifs; perfluorocyclic rigid motifs; small oxygenated-ring bridges.
- Best use:
  structural baseline and local-edit control.

Detailed file:

- `../ECFP/morgan_radius2_2048bits/cluster_interpretation_and_expansion.md`

## SMILES Transformer

- Main meaning:
  strongest fine-grained chemistry partition.
- Most important clusters:
  aromatic fluorinated ethers; phosphate or phosphite additives; cyclic carbonates; sulfone or imide motifs; compact ester islands; several fluorinated ether subfamilies.
- Best use:
  final detailed chemistry-space interpretation.

Detailed file:

- `../Smiles_LLM/smiles_transformer_pretrained/cluster_interpretation_and_expansion.md`

## GROVER

- Main meaning:
  strongest graph-based partition.
- Most important clusters:
  aromatic additive region; cyclic carbonate region; compact perfluoro ester region; long-chain ether region; short ether region; salt-like sulfone region; phosphorus-rich bridge region.
- Best use:
  graph-space corroboration of the chemically meaningful regions seen in sequence space.

Detailed file:

- `../GNN/pretrained_grover_graph/cluster_interpretation_and_expansion.md`
""",
    )


def write_selected_best_data_readme(path: Path) -> None:
    write_text(
        path,
        """# Data Folder

This folder stores the data artifacts for the selected best methods only.

Top-level files:

- `analysis_dataset.csv`
  - Standardized molecule table.
- `dataset_summary.json`
  - Dataset-level preprocessing summary.
- `method_summary.json`
  - Method summary restricted to the three selected best methods.
- `quality_assessment/`
  - Quality summary restricted to the three selected best methods.
  - Includes the cross-method score table and score explanation.

Subfolders:

- `ecfp/`
  - Selected fingerprint baseline artifacts.
- `smiles_transformer_pretrained/`
  - Selected sequence-model artifacts.
- `gnn_grover/`
  - Selected graph-model artifacts.
""",
    )


def copy_selected_best_bundle(source_runs_dir: Path) -> None:
    primary_run_dir = source_runs_dir / SELECTED_BEST_SOURCE_RUN
    destination_dir = CURATED_DIR / SELECTED_BEST_DIR
    data_dir = destination_dir / "data"
    figures_dir = destination_dir / "figures"
    quality_dir = data_dir / "quality_assessment"

    destination_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)
    quality_dir.mkdir(parents=True, exist_ok=True)

    copy_path(primary_run_dir / "analysis_dataset.csv", data_dir / "analysis_dataset.csv")
    copy_path(primary_run_dir / "dataset_summary.json", data_dir / "dataset_summary.json")

    selected_method_names = {item["method"] for item in SELECTED_METHOD_LAYOUT}
    full_method_summary = read_json(primary_run_dir / "method_summary.json")
    filtered_methods = [
        row for row in full_method_summary.get("methods", [])
        if isinstance(row, dict) and row.get("name") in selected_method_names
    ]
    write_json(data_dir / "method_summary.json", {"methods": filtered_methods})

    method_rows, cluster_rows, method_payload = load_quality_tables(primary_run_dir)
    filtered_method_rows = [row for row in method_rows if row.get("method") in selected_method_names]
    filtered_cluster_rows = [row for row in cluster_rows if row.get("method") in selected_method_names]
    write_csv(quality_dir / "method_quality_summary.csv", filtered_method_rows)
    write_csv(quality_dir / "cluster_quality_summary.csv", filtered_cluster_rows)
    if method_payload is not None:
        filtered_payload_rows = [
            row for row in method_payload.get("methods", [])
            if isinstance(row, dict) and row.get("method") in selected_method_names
        ]
        write_json(quality_dir / "method_quality_summary.json", {"methods": filtered_payload_rows})
    write_quality_assessment_readme(quality_dir / "README.md")

    for item in SELECTED_METHOD_LAYOUT:
        source_run_dir = source_runs_dir / item["source_run"]
        source_method_dir = source_run_dir / item["method"]
        target_method_dir = data_dir / item["output_name"]
        copy_method_artifacts(source_method_dir, target_method_dir, figures_dir, item["output_name"])

    write_selected_best_readme(destination_dir / "README.md")
    write_selected_best_summary(destination_dir / "method_selection_summary.md")
    write_selected_best_cluster_notes(destination_dir / "cluster_interpretation_and_expansion.md")
    write_selected_best_data_readme(data_dir / "README.md")
    write_figures_readme(figures_dir / "README.md", "smiles_transformer_pretrained_projection.png")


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
        write_text(destination_dir / "cluster_interpretation_and_expansion.md", METHOD_CLUSTER_GUIDANCE[item["name"]])


def archive_raw_runs(source_runs_dir: Path) -> None:
    if source_runs_dir != RAW_RUNS_DIR:
        return
    ARCHIVE_RUNS_DIR.parent.mkdir(parents=True, exist_ok=True)
    if ARCHIVE_RUNS_DIR.exists():
        shutil.rmtree(ARCHIVE_RUNS_DIR)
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
    copy_selected_best_bundle(source_runs_dir)

    for item in METHOD_LAYOUT:
        copy_method_bundle(source_runs_dir, item)

    archive_raw_runs(source_runs_dir)


if __name__ == "__main__":
    main()
