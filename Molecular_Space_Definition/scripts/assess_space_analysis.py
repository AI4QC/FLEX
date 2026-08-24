from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.metrics import normalized_mutual_info_score, silhouette_score


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Assess molecular space analysis outputs without using ECFP as ground truth.")
    parser.add_argument(
        "--output-dir",
        type=str,
        required=True,
        help="Path to a space analysis output directory such as space_analysis_outputs_pretrained.",
    )
    return parser.parse_args()


def read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Dict[str, Any]) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def primary_role(series: pd.Series) -> pd.Series:
    return series.fillna("").astype(str).str.split(";").str[0].replace("", "unlabeled")


def metric_for_method(method_name: str) -> str:
    return "jaccard" if method_name == "ecfp" else "cosine"


def weighted_cluster_purity(cluster_df: pd.DataFrame, label_column: str) -> float:
    non_noise = cluster_df.loc[cluster_df["cluster_label"] != -1].copy()
    if non_noise.empty:
        return 0.0
    total = len(non_noise)
    purity_sum = 0.0
    for cluster_label, sub_df in non_noise.groupby("cluster_label"):
        counts = sub_df[label_column].value_counts(dropna=False)
        purity_sum += float(counts.iloc[0]) if not counts.empty else 0.0
    return purity_sum / float(total)


def mean_within_cluster_similarity(similarity: np.ndarray, labels: np.ndarray) -> float:
    values: List[float] = []
    for cluster_label in sorted(set(labels.tolist()) - {-1}):
        idxs = np.flatnonzero(labels == cluster_label)
        if len(idxs) < 2:
            continue
        block = similarity[np.ix_(idxs, idxs)]
        tri = block[np.triu_indices_from(block, k=1)]
        if tri.size:
            values.append(float(np.mean(tri)))
    return float(np.mean(values)) if values else 0.0


def mean_nearest_cluster_similarity(similarity: np.ndarray, labels: np.ndarray) -> float:
    values: List[float] = []
    clusters = sorted(set(labels.tolist()) - {-1})
    for cluster_label in clusters:
        idxs = np.flatnonzero(labels == cluster_label)
        if len(idxs) == 0:
            continue
        candidate_values: List[float] = []
        for other_label in clusters:
            if other_label == cluster_label:
                continue
            other_idxs = np.flatnonzero(labels == other_label)
            if len(other_idxs) == 0:
                continue
            cross_block = similarity[np.ix_(idxs, other_idxs)]
            candidate_values.append(float(np.mean(cross_block)))
        if candidate_values:
            values.append(float(max(candidate_values)))
    return float(np.mean(values)) if values else 0.0


def compute_silhouette(features: np.ndarray, labels: np.ndarray, metric: str) -> float | None:
    mask = labels != -1
    filtered_labels = labels[mask]
    if len(filtered_labels) < 3 or len(set(filtered_labels.tolist())) < 2:
        return None
    filtered_features = features[mask]
    try:
        if metric == "jaccard":
            return float(silhouette_score(filtered_features.astype(bool), filtered_labels, metric=metric))
        return float(silhouette_score(filtered_features, filtered_labels, metric=metric))
    except Exception:
        return None


def cluster_rows(df: pd.DataFrame, similarity: np.ndarray, method_name: str) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for cluster_label, sub_df in df.groupby("cluster_label"):
        idxs = sub_df.index.to_numpy(dtype=int)
        family_counts = sub_df["electrolyte_family"].value_counts()
        role_counts = primary_role(sub_df["roles"]).value_counts()
        if len(idxs) >= 2:
            block = similarity[np.ix_(idxs, idxs)]
            tri = block[np.triu_indices_from(block, k=1)]
            mean_similarity = float(np.mean(tri)) if tri.size else 1.0
        else:
            mean_similarity = 1.0
        rows.append(
            {
                "method": method_name,
                "cluster_label": int(cluster_label),
                "size": int(len(sub_df)),
                "fraction": float(len(sub_df) / len(df)),
                "noise": bool(int(cluster_label) == -1),
                "dominant_family": str(family_counts.index[0]) if not family_counts.empty else "",
                "family_purity": float(family_counts.iloc[0] / len(sub_df)) if not family_counts.empty else 0.0,
                "dominant_primary_role": str(role_counts.index[0]) if not role_counts.empty else "",
                "primary_role_purity": float(role_counts.iloc[0] / len(sub_df)) if not role_counts.empty else 0.0,
                "median_mw": float(sub_df["mw"].median()),
                "median_n_fluorine": float(sub_df["n_fluorine"].median()),
                "mean_within_cluster_similarity": mean_similarity,
            }
        )
    return rows


def normalize_series(values: pd.Series) -> pd.Series:
    min_value = float(values.min())
    max_value = float(values.max())
    if max_value - min_value < 1e-12:
        return pd.Series(np.ones(len(values), dtype=float), index=values.index)
    return (values - min_value) / (max_value - min_value)


def cluster_balance_score(values: pd.Series) -> pd.Series:
    return normalize_series(1.0 - values)


def cluster_count_preference(n_clusters: pd.Series) -> pd.Series:
    scores: List[float] = []
    for value in n_clusters.tolist():
        clusters = int(value)
        if 4 <= clusters <= 10:
            scores.append(1.0)
        elif clusters == 3 or 11 <= clusters <= 12:
            scores.append(0.65)
        elif clusters == 2 or 13 <= clusters <= 14:
            scores.append(0.25)
        elif clusters >= 1:
            scores.append(0.05)
        else:
            scores.append(0.0)
    return pd.Series(scores, index=n_clusters.index, dtype=float)


def build_method_report(df: pd.DataFrame) -> str:
    lines = ["# Space Quality Report", ""]
    lines.append("## Method Ranking")
    for _, row in df.sort_values("heuristic_overall_score", ascending=False).iterrows():
        lines.append(
            f"- {row['method']}: score={row['heuristic_overall_score']:.3f}, "
            f"coverage={row['clustered_fraction']:.3f}, "
            f"core={row['core_clustered_fraction']:.3f}, "
            f"border={row['border_reassigned_fraction']:.3f}, "
            f"silhouette={row['silhouette_non_noise']}, "
            f"family_purity={row['weighted_family_purity']:.3f}, "
            f"cluster_gap={row['cluster_similarity_gap']:.3f}, "
            f"largest_cluster_fraction={row['largest_cluster_fraction']:.3f}"
        )
    lines.append("")
    lines.append("## Per-Axis Leaders")
    top_row = df.sort_values("heuristic_overall_score", ascending=False).iloc[0]
    noisy_row = df.sort_values("noise_fraction", ascending=False).iloc[0]
    coverage_row = df.sort_values("clustered_fraction", ascending=False).iloc[0]
    silhouette_row = df.sort_values("silhouette_non_noise", ascending=False).iloc[0]
    purity_row = df.sort_values("weighted_family_purity", ascending=False).iloc[0]
    gap_row = df.sort_values("cluster_similarity_gap", ascending=False).iloc[0]
    balance_row = df.sort_values("largest_cluster_fraction", ascending=True).iloc[0]
    lines.append(
        f"- Highest heuristic overall score: {top_row['method']} "
        f"(used only as a compact summary heuristic, not as a single source of truth)."
    )
    lines.append(
        f"- Best coverage / lowest noise: {coverage_row['method']} "
        f"(clustered_fraction={coverage_row['clustered_fraction']:.3f})."
    )
    lines.append(
        f"- Strongest geometric separation: {silhouette_row['method']} "
        f"(silhouette={silhouette_row['silhouette_non_noise']})."
    )
    lines.append(
        f"- Highest family purity among clustered points: {purity_row['method']} "
        f"(weighted_family_purity={purity_row['weighted_family_purity']:.3f})."
    )
    lines.append(
        f"- Largest within-vs-between similarity gap: {gap_row['method']} "
        f"(cluster_gap={gap_row['cluster_similarity_gap']:.3f})."
    )
    lines.append(
        f"- Most balanced cluster-size profile: {balance_row['method']} "
        f"(largest_cluster_fraction={balance_row['largest_cluster_fraction']:.3f})."
    )
    lines.append(
        f"- Most exploratory / fragmented method: {noisy_row['method']} "
        f"(noise_fraction={noisy_row['noise_fraction']:.3f})."
    )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    args = parse_args()
    output_dir = Path(args.output_dir).resolve()
    method_summary = read_json(output_dir / "method_summary.json")
    quality_dir = output_dir / "quality_assessment"
    quality_dir.mkdir(parents=True, exist_ok=True)

    method_rows: List[Dict[str, Any]] = []
    cluster_summary_rows: List[Dict[str, Any]] = []

    for method in method_summary["methods"]:
        method_name = method["name"]
        method_dir = output_dir / method_name
        projection_path = method_dir / f"{method_name}_projection.csv"
        features_path = method_dir / f"{method_name}_features.npy"
        similarity_path = method_dir / f"{method_name}_similarity.npy"
        if not projection_path.exists() or not features_path.exists() or not similarity_path.exists():
            continue

        df = pd.read_csv(projection_path)
        df["primary_role"] = primary_role(df["roles"])
        features = np.load(features_path)
        similarity = np.load(similarity_path)
        labels = df["cluster_label"].to_numpy(dtype=int)
        assignment_stage = (
            df["cluster_assignment_stage"].astype(str)
            if "cluster_assignment_stage" in df.columns
            else pd.Series(["clustered" if label != -1 else "noise" for label in labels])
        )

        clustered_mask = labels != -1
        clustered_fraction = float(np.mean(clustered_mask))
        noise_fraction = float(1.0 - clustered_fraction)
        core_clustered_fraction = float(np.mean(assignment_stage == "core"))
        border_reassigned_fraction = float(np.mean(assignment_stage == "border_reassigned"))
        silhouette = compute_silhouette(features, labels, metric_for_method(method_name))
        family_purity = weighted_cluster_purity(df, "electrolyte_family")
        role_purity = weighted_cluster_purity(df.assign(primary_role=df["primary_role"]), "primary_role")
        if clustered_mask.sum() >= 2 and len(set(labels[clustered_mask].tolist())) >= 2:
            family_nmi = float(
                normalized_mutual_info_score(
                    df.loc[clustered_mask, "electrolyte_family"],
                    labels[clustered_mask],
                )
            )
            role_nmi = float(
                normalized_mutual_info_score(
                    df.loc[clustered_mask, "primary_role"],
                    labels[clustered_mask],
                )
            )
        else:
            family_nmi = 0.0
            role_nmi = 0.0

        within_similarity = mean_within_cluster_similarity(similarity, labels)
        nearest_similarity = mean_nearest_cluster_similarity(similarity, labels)
        similarity_gap = within_similarity - nearest_similarity

        non_noise_sizes = df.loc[clustered_mask, "cluster_label"].value_counts()
        largest_cluster_fraction = (
            float(non_noise_sizes.iloc[0] / clustered_mask.sum()) if not non_noise_sizes.empty else 0.0
        )

        method_rows.append(
            {
                "method": method_name,
                "feature_dim": int(method["feature_dim"]),
                "n_clusters": int(method["n_clusters"]),
                "clustered_fraction": clustered_fraction,
                "noise_fraction": noise_fraction,
                "core_clustered_fraction": core_clustered_fraction,
                "border_reassigned_fraction": border_reassigned_fraction,
                "largest_cluster_fraction": largest_cluster_fraction,
                "silhouette_non_noise": silhouette,
                "weighted_family_purity": family_purity,
                "weighted_primary_role_purity": role_purity,
                "family_nmi": family_nmi,
                "primary_role_nmi": role_nmi,
                "mean_within_cluster_similarity": within_similarity,
                "mean_nearest_cluster_similarity": nearest_similarity,
                "cluster_similarity_gap": similarity_gap,
                "mean_local_density_score": float(df["local_density_score"].mean()),
                "notes": str(method.get("notes", "")),
            }
        )
        cluster_summary_rows.extend(cluster_rows(df, similarity, method_name))

    method_df = pd.DataFrame(method_rows)
    if method_df.empty:
        raise RuntimeError(f"No method outputs were found in {output_dir}")

    score_components = pd.DataFrame(index=method_df.index)
    score_components["coverage"] = method_df["clustered_fraction"]
    score_components["purity"] = normalize_series(method_df["weighted_family_purity"])
    score_components["label_alignment"] = normalize_series(
        0.5 * (method_df["family_nmi"] + method_df["primary_role_nmi"])
    )
    score_components["separation"] = normalize_series(method_df["cluster_similarity_gap"])
    silhouette_fill = method_df["silhouette_non_noise"].fillna(method_df["silhouette_non_noise"].min(skipna=True))
    score_components["silhouette"] = normalize_series(silhouette_fill)
    score_components["balance"] = cluster_balance_score(method_df["largest_cluster_fraction"])
    score_components["granularity"] = cluster_count_preference(method_df["n_clusters"])
    method_df["heuristic_overall_score"] = score_components.mean(axis=1)

    cluster_df = pd.DataFrame(cluster_summary_rows)

    method_df.sort_values("heuristic_overall_score", ascending=False).to_csv(
        quality_dir / "method_quality_summary.csv",
        index=False,
        encoding="utf-8-sig",
    )
    cluster_df.sort_values(["method", "noise", "size"], ascending=[True, True, False]).to_csv(
        quality_dir / "cluster_quality_summary.csv",
        index=False,
        encoding="utf-8-sig",
    )
    write_json(
        quality_dir / "method_quality_summary.json",
        {"methods": method_df.sort_values("heuristic_overall_score", ascending=False).to_dict(orient="records")},
    )
    (quality_dir / "method_quality_report.md").write_text(
        build_method_report(method_df),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
