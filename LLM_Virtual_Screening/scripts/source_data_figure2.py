"""Prepare source-data sections for the current Figure 2."""

from decimal import Decimal
from hashlib import sha256
import json
from math import isclose

import numpy as np
import pandas as pd


def _check_projection(frame, expected_count, source_name):
    if (
        len(frame) != expected_count
        or frame["analysis_id"].nunique() != expected_count
        or not np.isfinite(frame[["UMAP_1", "UMAP_2"]].to_numpy()).all()
    ):
        raise ValueError(f"Unexpected Figure 2 projection records in {source_name}")


def _indexed(frame, columns):
    return frame.set_index("analysis_id")[columns].sort_index()


def _check_digest(path, expected):
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Figure 2 input differs from the audited file {path.name}")


def _read_representation_scores(path):
    history = json.loads(path.read_text(encoding="utf-8"))
    methods = history["representations"]
    definition = history["score_definition"]
    metrics = definition["metric_weights"]
    weights = {metric: Decimal(weight) for metric, weight in metrics.items()}
    if len(methods) != 3 or len(metrics) != 5 or set(weights.values()) != {Decimal("0.2")}:
        raise ValueError("Expected five equally weighted metrics for three representations")

    direct_rows = []
    overall = {method["method"]: Decimal(0) for method in methods}
    for metric, weight in weights.items():
        values = [Decimal(method["raw_metrics"][metric]) for method in methods]
        lower, upper = min(values), max(values)
        benefit_direction = "lower" if metric in definition["lower_is_better"] else "higher"
        for method, value in zip(methods, values):
            numerator = upper - value if benefit_direction == "lower" else value - lower
            normalized = numerator / (upper - lower)
            historical = float(method["min_max_desirability"][metric])
            if not isclose(float(normalized), historical, rel_tol=0, abs_tol=1e-12):
                raise ValueError(f"Historical Figure 2 normalization differs for {metric}")
            overall[method["method"]] += normalized * weight
            direct_rows.append(
                {
                    "metric": metric,
                    "representation": method["display_name"],
                    "raw_value": float(value),
                    "benefit_direction": benefit_direction,
                    "weight": float(weight),
                    "normalized_value": float(normalized),
                }
            )

    # These are the text labels in the formally included Figure 2 PDF.
    printed_bars = {"ECFP": 0.113, "GROVER": 0.533, "SMILES Transformer": 0.875}
    bar_rows = []
    for method in methods:
        name = method["display_name"]
        score = float(overall[method["method"]])
        label = float(method["overall_score_display_3dp"])
        if (
            not isclose(score, float(method["overall_score"]), rel_tol=0, abs_tol=1e-12)
            or round(score, 3) != label
            or printed_bars[name] != label
        ):
            raise ValueError(f"Figure 2 bar score does not reproduce the formal figure for {name}")
        bar_rows.append(
            {"representation": name, "overall_score": score, "displayed_score": label}
        )
    return pd.DataFrame(direct_rows), pd.DataFrame(bar_rows)


def prepare_figure2(fig, canon, manuscript, base, panel, section, read):
    """Read the retained inputs and emit the sections for current panels a–c."""
    proposal = fig / "work/F2/proposal_20261127"
    stage0 = proposal / "round4_stage0"
    final = fig / "work/F2/archived_umap_20261130"
    formal_pdf = manuscript / "figures/main/Figure2.pdf"
    final_ppt = final / "Figure2.pptx"
    final_check = final / "independent_qa.json"
    caption = manuscript / "sections/3_Results.tex"
    artwork = json.loads(final_check.read_text(encoding="utf-8"))
    _check_digest(formal_pdf, artwork["pdf_sha256"])
    _check_digest(final_ppt, artwork["pptx_sha256"])
    panel(
        2,
        "a",
        "Definition and staged expansion workflow",
        [
            section(
                "F2_a_schematic",
                pd.DataFrame(
                    [
                        {
                            "content_type": "Schematic",
                            "description": (
                                "Literature mining and structure curation, comparison of "
                                "molecular representations, and LLM-guided expansion with "
                                "RDKit checks and PubChem matching."
                            ),
                            "literature_molecule_count": 822,
                            "expansion_stage_count": 10,
                            "expanded_molecule_count": 24327,
                        }
                    ]
                ),
                [formal_pdf, final_ppt, caption, final_check],
                "The counts are printed labels in the workflow.",
            )
        ],
    )

    literature_dir = canon / "Molecular_Space_Definition/outputs/space_analysis/current_822/data"
    source_check = proposal / "cloud/source_check.json"
    cloud = json.loads(source_check.read_text(encoding="utf-8"))
    palette = {int(label): "#" + style["srgb"] for label, style in artwork["st_styles"].items()}
    stage0_path = stage0 / "plotted_stage0.csv"
    stage0_projection_path = stage0 / "run/selected_projection.csv"
    stage0_audit = stage0 / "plotted_stage0_audit.json"
    stage0_metadata = json.loads(stage0_audit.read_text(encoding="utf-8"))
    _check_digest(stage0_projection_path, stage0_metadata["source_sha256"])
    stage0_points = read(stage0_path)
    _check_projection(stage0_points, 822, stage0_path.name)
    stage0_source = read(stage0_projection_path).rename(columns={"x": "UMAP_1", "y": "UMAP_2"})
    coordinate_columns = ["UMAP_1", "UMAP_2", "cluster_label"]
    if not _indexed(stage0_source, coordinate_columns).equals(
        _indexed(stage0_points, coordinate_columns)
    ):
        raise ValueError("Figure 2b/c plotted Stage 0 coordinates differ from the selected projection")

    sections_b = []
    for method, directory, filename, name in [
        ("ECFP", "ecfp", "ecfp_projection.csv", "ecfp"),
        ("GROVER", "gnn", "gnn_projection.csv", "grover"),
    ]:
        path = literature_dir / directory / filename
        expected = artwork["panels"][method]
        _check_digest(path, expected["csv_sha256"])
        points = read(path)[
            ["analysis_id", "smiles_canonical", "x", "y", "cluster_label", "cluster_confidence"]
        ].rename(columns={"smiles_canonical": "SMILES", "x": "UMAP_1", "y": "UMAP_2"})
        _check_projection(points, 822, path.name)
        if not _indexed(points, ["SMILES"]).equals(_indexed(stage0_points, ["SMILES"])):
            raise ValueError(f"Figure 2 literature molecule identities differ for {method}")
        points["marker_fill_hex"] = points["cluster_label"].map(palette)
        cluster_counts = {
            str(label): count for label, count in points["cluster_label"].value_counts().items()
        }
        if cluster_counts != expected["cluster_count"]:
            raise ValueError(f"Figure 2 cluster membership counts differ for {method}")
        sections_b.append(
            section(
                f"F2_b_{name}_projection",
                points,
                [path, final_check, formal_pdf],
                f"Plotted {method} UMAP coordinates and HDBSCAN cluster labels for the 822 literature molecules. "
                "Cluster -1 denotes noise.",
            )
        )

    frozen_st_path = literature_dir / "st/smiles_transformer_projection.csv"
    _check_digest(frozen_st_path, cloud["panels"]["d"]["frozen_cluster_table_sha256"])
    frozen_st = read(frozen_st_path).rename(columns={"smiles_canonical": "SMILES"})
    identity_columns = ["SMILES", "cluster_label"]
    if not _indexed(frozen_st, identity_columns).equals(_indexed(stage0_points, identity_columns)):
        raise ValueError("The Figure 2 Stage 0 display differs from the frozen literature identity or clusters")
    transformer = stage0_points.merge(
        frozen_st[["analysis_id", "cluster_confidence"]], on="analysis_id", validate="one_to_one"
    )
    transformer["marker_fill_hex"] = transformer["cluster_label"].map(palette)
    sections_b.append(
        section(
            "F2_b_smiles_transformer_projection",
            transformer,
            [stage0_path, stage0_projection_path, stage0_audit, frozen_st_path, source_check, final_check, formal_pdf],
            "Published 2D display coordinates for n_neighbors=10, min_dist=0.25, and seed=42. "
            "HDBSCAN cluster labels and confidence come from the frozen clustering. "
            "Cluster -1 denotes noise.",
        )
    )

    metric_path = stage0 / "historical_representation_metrics.json"
    metrics, bars = _read_representation_scores(metric_path)
    sections_b.extend(
        [
            section(
                "F2_b_direct_metrics",
                metrics,
                [metric_path],
                "Five full-precision metrics per representation. For the two-dimensional UMAP "
                "projections used for trustworthiness (Supplementary Table S1), values at k = 15 "
                "are averaged over three seeds. NMI and silhouette use clustered molecules. "
                "Silhouette uses the original representation space.",
            ),
            section(
                "F2_b_representation_scores",
                bars,
                [metric_path, formal_pdf],
                "The bars use the equally weighted mean of the five within-metric min–max "
                "desirability scores. Smaller largest-cluster fractions receive higher scores. "
                "The displayed score column gives the labels printed on the bars.",
            ),
        ]
    )
    panel(2, "b", "Literature projections and representation scores", sections_b)

    expanded_points_path = canon / (
        "Molecular_Space_Generation/outputs/staged_generation_20k_current822/figures/"
        "stage_10_fixed_reference_evolution/fixed_reference_stage_points.csv"
    )
    expanded_projection_path = canon / (
        "Molecular_Space_Definition/outputs/space_analysis/stage_10_expanded_24327/data/"
        "st/smiles_transformer_projection.csv"
    )
    expanded_audit = fig / "work/mentor/F2_cloud_check.json"
    expanded_metadata = json.loads(expanded_audit.read_text(encoding="utf-8"))
    _check_digest(expanded_points_path, expanded_metadata["source_sha256"])
    _check_digest(expanded_projection_path, expanded_metadata["coordinate_crosscheck_sha256"])
    expanded = read(expanded_points_path)[
        ["analysis_id", "smiles_canonical", "x", "y", "cluster_label", "molecule_stage"]
    ].rename(columns={"smiles_canonical": "SMILES", "x": "UMAP_1", "y": "UMAP_2"})
    _check_projection(expanded, 24327, expanded_points_path.name)
    frozen_expanded = read(expanded_projection_path).rename(
        columns={"smiles_canonical": "SMILES", "x": "UMAP_1", "y": "UMAP_2"}
    )
    if not expanded.set_index("SMILES")[coordinate_columns].sort_index().equals(
        frozen_expanded.set_index("SMILES")[coordinate_columns].sort_index()
    ):
        raise ValueError("Figure 2c main-map coordinates differ from the fixed expanded reference")

    stage_by_tag = {"basis_822": 0, **{f"stage{n:02d}": n for n in range(1, 11)}}
    expanded["expansion_stage"] = expanded["molecule_stage"].map(stage_by_tag)
    counts = {int(stage): count for stage, count in expanded_metadata["stage_counts"].items()}
    if expanded["expansion_stage"].isna().any() or expanded.groupby("expansion_stage").size().to_dict() != counts:
        raise ValueError("Figure 2c main-map stage counts differ from the verified plot")
    main_literature = expanded.loc[expanded["expansion_stage"] == 0, "SMILES"]
    if set(main_literature) != set(stage0_points["SMILES"]):
        raise ValueError("Figure 2c Stage 0 inset and main map contain different literature molecules")
    inset = stage0_points.copy()
    inset["expansion_stage"] = 0
    inset["marker_fill_hex"] = "#" + stage0_metadata["stage0_fill"]
    panel(
        2,
        "c",
        "Expanded molecular space and Stage 0 inset",
        [
            section(
                "F2_c_expanded_space",
                expanded,
                [expanded_points_path, expanded_projection_path, expanded_audit, formal_pdf],
                "Fixed-reference UMAP coordinates for all 24,327 molecules. Stage 0 contains "
                "822 literature molecules. Generated molecules are coloured by stages 1–10.",
            ),
            section(
                "F2_c_stage0_inset",
                inset,
                [stage0_path, stage0_projection_path, stage0_audit, final_check, formal_pdf],
                "The 822 inset coordinates are identical to those of the SMILES Transformer "
                "projection in Fig. 2b. The inset uses one marker colour for literature molecules.",
            ),
        ],
    )
