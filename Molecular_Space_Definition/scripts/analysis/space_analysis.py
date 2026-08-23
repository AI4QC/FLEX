
from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import os
import re
import sys
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from rdkit import Chem, DataStructs
from rdkit.Chem import Descriptors, rdFingerprintGenerator
from rdkit.Chem.rdchem import BondType, HybridizationType
from sklearn.cluster import AgglomerativeClustering
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE
from sklearn.metrics import normalized_mutual_info_score, silhouette_score
from sklearn.metrics.pairwise import cosine_similarity

from Molecular_Space_Definition.scripts.common.chemistry_utils import (
    canonicalize_smiles,
    classify_electrolyte_family,
    count_fragments,
    total_formal_charge,
)


logger = logging.getLogger(__name__)


PROJECT_ROOT = Path(__file__).resolve().parents[3]
PROJECT_DIR = PROJECT_ROOT / "Molecular_Space_Definition"
MODEL_DIR = PROJECT_DIR / "models"
THIRD_PARTY_DIR = PROJECT_DIR / "third_party"

DEFAULT_SEED_JSONL = (
    PROJECT_ROOT
    / "Literature_Mining"
    / "molecule_extraction"
    / "results"
    / "clean_data_result"
    / "fluorinated_electrolytes_clean.jsonl"
)
DEFAULT_OUTPUT_DIR = PROJECT_DIR / "outputs" / "space_analysis_working" / "latest_run"

DEFAULT_LOCAL_CHEMBERTA_DIR = MODEL_DIR / "chemberta" / "DeepChem_ChemBERTa-77M-MTR"
DEFAULT_SMILES_TRANSFORMER_DIR = MODEL_DIR / "smiles_transformer"
DEFAULT_MHG_GED_DIR = MODEL_DIR / "mhg_ged"
DEFAULT_MHG_GED_SOURCE_DIR = THIRD_PARTY_DIR / "mhg_space" / "models"
DEFAULT_GROVER_CACHE_DIR = MODEL_DIR / "grover" / "huggingmolecules_cache"
DEFAULT_GROVER_SOURCE_DIR = THIRD_PARTY_DIR / "huggingmolecules_src" / "huggingmolecules-main" / "src"

DEFAULT_SMILES_MODEL = (
    str(DEFAULT_LOCAL_CHEMBERTA_DIR) if DEFAULT_LOCAL_CHEMBERTA_DIR.exists() else "DeepChem/ChemBERTa-77M-MTR"
)
DEFAULT_SMILES_POOLING = "cls"
DEFAULT_GRAPH_MODEL = "local_mpnn"
MORGAN_GENERATOR = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)

GRAPH_ELEMENTS = ["B", "C", "N", "O", "F", "P", "S", "Cl", "Br", "I", "Si"]
GRAPH_HYBRIDIZATIONS = [
    HybridizationType.SP,
    HybridizationType.SP2,
    HybridizationType.SP3,
    HybridizationType.SP3D,
    HybridizationType.SP3D2,
]
GRAPH_BOND_TYPES = [
    BondType.SINGLE,
    BondType.DOUBLE,
    BondType.TRIPLE,
    BondType.AROMATIC,
]


@dataclass
class SpaceMethodResult:
    name: str
    feature_dim: int
    n_molecules: int
    reduction_method: str
    cluster_method: str
    artifact_prefix: str
    n_clusters: int
    n_noise: int
    notes: str = ""


@dataclass
class SpaceMethodArtifacts:
    result: SpaceMethodResult
    cluster_labels: np.ndarray
    neighbor_indices: List[List[int]]
    local_density_scores: np.ndarray
    cluster_confidence: np.ndarray
    cluster_assignment_stage: np.ndarray


@dataclass
class ClusterAssignmentArtifacts:
    labels: np.ndarray
    method: str
    confidence: np.ndarray
    assignment_stage: np.ndarray
    cluster_space_method: str
    cluster_space_metric: str
    tuning_notes: str


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Analyze molecular space for literature-derived electrolyte molecules "
            "using multiple representations."
        )
    )
    parser.add_argument("--seed-jsonl", type=str, default=str(DEFAULT_SEED_JSONL))
    parser.add_argument("--output-dir", type=str, default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument(
        "--methods",
        nargs="+",
        default=["ecfp", "smiles_lm", "gnn"],
        choices=["ecfp", "smiles_lm", "smiles_transformer", "gnn"],
        help="Representations to run.",
    )
    parser.add_argument(
        "--keep-nonneutral",
        action="store_true",
        help="Keep charged molecules in the main analysis set.",
    )
    parser.add_argument(
        "--keep-multifragment",
        action="store_true",
        help="Keep multi-fragment molecules in the main analysis set.",
    )
    parser.add_argument(
        "--smiles-model",
        type=str,
        default=DEFAULT_SMILES_MODEL,
        help="HuggingFace model id for SMILES language-model embeddings.",
    )
    parser.add_argument(
        "--graph-model",
        type=str,
        default=DEFAULT_GRAPH_MODEL,
        choices=["local_mpnn", "mhg_ged", "grover_base"],
        help=(
            "Local graph backend. Precomputed features via --gnn-embedding-file still take priority."
        ),
    )
    parser.add_argument(
        "--smiles-embedding-file",
        type=str,
        default=None,
        help="Optional .npy file with precomputed SMILES LM embeddings.",
    )
    parser.add_argument(
        "--smiles-pooling",
        type=str,
        default=DEFAULT_SMILES_POOLING,
        choices=["cls", "mean"],
        help="Pooling strategy for ChemBERTa-style transformer embeddings.",
    )
    parser.add_argument(
        "--smiles-transformer-model-dir",
        type=str,
        default=str(DEFAULT_SMILES_TRANSFORMER_DIR),
        help="Directory containing SMILES Transformer assets such as vocab.pkl and trfm_12_23000.pkl.",
    )
    parser.add_argument(
        "--gnn-embedding-file",
        type=str,
        default=None,
        help="Optional .npy file with precomputed GNN embeddings.",
    )
    parser.add_argument(
        "--mhg-model-dir",
        type=str,
        default=str(DEFAULT_MHG_GED_DIR),
        help="Directory containing the local MHG-GED weight file pytorch_model.bin.",
    )
    parser.add_argument(
        "--mhg-source-dir",
        type=str,
        default=str(DEFAULT_MHG_GED_SOURCE_DIR),
        help="Directory containing the downloaded MHG-GED source package root with mhg_model/.",
    )
    parser.add_argument(
        "--grover-cache-dir",
        type=str,
        default=str(DEFAULT_GROVER_CACHE_DIR),
        help="Directory containing local GROVER config/weight files downloaded by huggingmolecules.",
    )
    parser.add_argument(
        "--grover-source-dir",
        type=str,
        default=str(DEFAULT_GROVER_SOURCE_DIR),
        help="Directory containing the huggingmolecules source tree used for GROVER loading.",
    )
    parser.add_argument(
        "--device",
        type=str,
        default="auto",
        choices=["auto", "cpu", "cuda"],
        help="Torch device selection for transformer inference.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=0,
        help="Override batch size for SMILES LM inference. Auto when 0.",
    )
    parser.add_argument(
        "--offline-models",
        action="store_true",
        help="Load transformer models from the local cache only.",
    )
    parser.add_argument(
        "--neighbors-k",
        type=int,
        default=5,
        help="Number of nearest neighbors to export per molecule.",
    )
    parser.add_argument(
        "--representatives-per-cluster",
        type=int,
        default=3,
        help="Number of representative molecules exported per cluster.",
    )
    parser.add_argument(
        "--tsne",
        action="store_true",
        help="Use t-SNE instead of PCA/UMAP fallback for 2D visualization.",
    )
    parser.add_argument(
        "--use-umap",
        action="store_true",
        help="Use UMAP for 2D projection when available.",
    )
    parser.add_argument(
        "--use-hdbscan",
        action="store_true",
        help="Use HDBSCAN for clustering when available.",
    )
    parser.add_argument(
        "--cluster-k",
        type=int,
        default=8,
        help="Fallback number of clusters for agglomerative clustering.",
    )
    parser.add_argument(
        "--max-hdbscan-clusters",
        type=int,
        default=30,
        help=(
            "Reject HDBSCAN candidates with more non-noise clusters than this value. "
            "Use 0 to disable. This prevents over-fragmented staged spaces."
        ),
    )
    parser.add_argument("--log-level", type=str, default="INFO")
    return parser


def configure_logging(level: str) -> None:
    numeric = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def ensure_dir(path: Path) -> None:
    os.makedirs(resolve_windows_path(path), exist_ok=True)


def load_jsonl_records(path: Path) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    with open(resolve_windows_path(path), "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
    return records


def molecule_basic_metadata(smiles: str) -> Dict[str, Any]:
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError(f"RDKit failed to parse SMILES: {smiles}")
    atom_symbols = [atom.GetSymbol() for atom in mol.GetAtoms()]
    return {
        "mw": float(Descriptors.MolWt(mol)),
        "n_atoms": int(mol.GetNumAtoms()),
        "n_heavy_atoms": int(mol.GetNumHeavyAtoms()),
        "n_fragments": int(count_fragments(mol)),
        "formal_charge": int(total_formal_charge(mol)),
        "n_fluorine": int(sum(1 for s in atom_symbols if s == "F")),
        "n_oxygen": int(sum(1 for s in atom_symbols if s == "O")),
        "n_nitrogen": int(sum(1 for s in atom_symbols if s == "N")),
        "n_sulfur": int(sum(1 for s in atom_symbols if s == "S")),
        "electrolyte_family": classify_electrolyte_family(smiles),
    }


def prepare_analysis_dataframe(
    raw_records: Sequence[Dict[str, Any]],
    keep_nonneutral: bool,
    keep_multifragment: bool,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    prepared: List[Dict[str, Any]] = []
    skipped = {"empty_smiles": 0, "parse_error": 0, "charged": 0, "multifragment": 0}
    seen: set[str] = set()

    for idx, rec in enumerate(raw_records):
        smiles_raw = str(rec.get("smiles", "")).strip()
        if not smiles_raw:
            skipped["empty_smiles"] += 1
            continue

        smiles_canonical = canonicalize_smiles(smiles_raw)
        if not smiles_canonical:
            skipped["parse_error"] += 1
            continue
        if smiles_canonical in seen:
            continue

        meta = molecule_basic_metadata(smiles_canonical)
        if not keep_nonneutral and meta["formal_charge"] != 0:
            skipped["charged"] += 1
            continue
        if not keep_multifragment and meta["n_fragments"] != 1:
            skipped["multifragment"] += 1
            continue

        seen.add(smiles_canonical)
        prepared.append(
            {
                "analysis_id": f"mol_{len(prepared)+1:04d}",
                "source_index": idx,
                "name": rec.get("molecule_name", ""),
                "smiles_raw": smiles_raw,
                "smiles_canonical": smiles_canonical,
                "formula": rec.get("formula", ""),
                "roles": ";".join(rec.get("roles", [])),
                "doi_count": int(rec.get("doi_count", 0) or 0),
                "verified_by": rec.get("verified_by", ""),
                **meta,
            }
        )

    df = pd.DataFrame(prepared)
    summary = {
        "n_input_records": len(raw_records),
        "n_analysis_records": int(len(df)),
        "skipped": skipped,
    }
    return df, summary


def save_dataframe(df: pd.DataFrame, path: Path) -> None:
    ensure_dir(path.parent)
    df.to_csv(resolve_windows_path(path), index=False, encoding="utf-8-sig")


def write_json(data: Dict[str, Any], path: Path) -> None:
    ensure_dir(path.parent)
    with open(resolve_windows_path(path), "w", encoding="utf-8") as handle:
        handle.write(json.dumps(data, ensure_ascii=False, indent=2))


def write_markdown(text: str, path: Path) -> None:
    ensure_dir(path.parent)
    with open(resolve_windows_path(path), "w", encoding="utf-8") as handle:
        handle.write(text)


def resolve_windows_path(path: Path) -> str:
    text = str(path)
    if os.name != "nt" or text.startswith("\\\\?\\"):
        return text
    return "\\\\?\\" + str(path.resolve(strict=False))


def compute_ecfp_features(smiles_list: List[str], radius: int = 2, n_bits: int = 2048) -> np.ndarray:
    generator = MORGAN_GENERATOR
    if radius != 2 or n_bits != 2048:
        generator = rdFingerprintGenerator.GetMorganGenerator(radius=radius, fpSize=n_bits)
    matrix = np.zeros((len(smiles_list), n_bits), dtype=np.float32)
    for i, smiles in enumerate(smiles_list):
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            raise ValueError(f"Invalid SMILES encountered during ECFP computation: {smiles}")
        fp = generator.GetFingerprint(mol)
        arr = np.zeros((n_bits,), dtype=np.int8)
        DataStructs.ConvertToNumpyArray(fp, arr)
        matrix[i] = arr
    return matrix


def compute_tanimoto_similarity(features: np.ndarray) -> np.ndarray:
    n = features.shape[0]
    sim = np.zeros((n, n), dtype=np.float32)
    bit_vectors = [DataStructs.ExplicitBitVect(features.shape[1]) for _ in range(n)]
    for i in range(n):
        on_bits = np.flatnonzero(features[i] > 0.5).tolist()
        for bit in on_bits:
            bit_vectors[i].SetBit(int(bit))
    for i in range(n):
        values = DataStructs.BulkTanimotoSimilarity(bit_vectors[i], bit_vectors)
        sim[i, :] = np.asarray(values, dtype=np.float32)
    return sim


def l2_normalize_rows(features: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(features, axis=1, keepdims=True)
    norms = np.clip(norms, 1e-12, None)
    return (features / norms).astype(np.float32)


def try_reduce_to_2d(
    features: np.ndarray,
    use_tsne: bool,
    use_umap: bool,
    metric: str = "euclidean",
) -> Tuple[np.ndarray, str]:
    if use_umap and not use_tsne:
        try:
            import umap

            fit_features = features.astype(bool) if metric == "jaccard" else features
            coords = umap.UMAP(
                n_components=2,
                n_neighbors=min(15, max(5, features.shape[0] // 25)),
                min_dist=0.1,
                metric=metric,
                random_state=42,
            ).fit_transform(fit_features)
            return coords.astype(np.float32), "umap"
        except Exception as exc:
            logger.warning("UMAP is unavailable; falling back to PCA. Reason: %s", exc)

    if not use_tsne:
        coords = PCA(n_components=2, random_state=42).fit_transform(features)
        return coords.astype(np.float32), "pca"

    perplexity = max(5, min(30, features.shape[0] // 8))
    coords = TSNE(
        n_components=2,
        init="pca",
        learning_rate="auto",
        random_state=42,
        perplexity=perplexity,
    ).fit_transform(features)
    return coords.astype(np.float32), "tsne"


def build_cluster_space(
    features: np.ndarray,
    metric: str,
    use_umap: bool,
) -> List[Tuple[np.ndarray, str, str]]:
    if len(features) < 5:
        return [(features.astype(np.float32), "original", metric)]

    spaces: List[Tuple[np.ndarray, str, str]] = []
    if use_umap:
        try:
            import umap

            fit_features = features.astype(bool) if metric == "jaccard" else features
            n_components = min(10, max(3, min(features.shape[0] - 1, features.shape[1])))
            neighbor_candidates = [
                10,
                15,
                min(30, max(10, features.shape[0] // 20)),
                50,
            ]
            for n_neighbors in sorted(set(int(x) for x in neighbor_candidates if 2 <= int(x) < len(features))):
                cluster_space = umap.UMAP(
                    n_components=n_components,
                    n_neighbors=n_neighbors,
                    min_dist=0.0,
                    metric=metric,
                    random_state=42,
                ).fit_transform(fit_features)
                spaces.append((cluster_space.astype(np.float32), f"umap_{n_components}d_nn{n_neighbors}", "euclidean"))
        except Exception as exc:
            logger.warning(
                "Cluster-space UMAP is unavailable; falling back to PCA/original features. Reason: %s",
                exc,
            )

    if features.shape[1] > 2:
        n_components = min(30, max(2, min(features.shape[0] - 1, features.shape[1])))
        cluster_space = PCA(n_components=n_components, random_state=42).fit_transform(features)
        spaces.append((cluster_space.astype(np.float32), f"pca_{n_components}d", "euclidean"))

    spaces.append((features.astype(np.float32), "original", metric))
    return spaces


def cluster_features(
    features: np.ndarray,
    n_clusters: int,
    metric: str = "euclidean",
) -> Tuple[np.ndarray, str]:
    if len(features) < 3:
        return np.zeros((len(features),), dtype=int), "single_cluster"
    if metric == "jaccard":
        model = AgglomerativeClustering(
            n_clusters=min(n_clusters, len(features)),
            metric="jaccard",
            linkage="average",
        )
        labels = model.fit_predict(features.astype(bool))
        return labels.astype(int), "agglomerative"
    model = AgglomerativeClustering(
        n_clusters=min(n_clusters, len(features)),
        metric=metric,
        linkage="average" if metric == "cosine" else "ward",
    )
    labels = model.fit_predict(features)
    return labels.astype(int), "agglomerative"


def primary_role_series(series: pd.Series) -> pd.Series:
    return series.fillna("").astype(str).str.split(";").str[0].replace("", "unlabeled")


def weighted_cluster_purity_from_labels(
    df: pd.DataFrame,
    labels: np.ndarray,
    label_column: str,
) -> float:
    non_noise_mask = labels != -1
    if int(np.sum(non_noise_mask)) == 0:
        return 0.0
    total = int(np.sum(non_noise_mask))
    purity_sum = 0.0
    working = df.loc[non_noise_mask, [label_column]].copy()
    working["cluster_label"] = labels[non_noise_mask]
    for _, sub_df in working.groupby("cluster_label"):
        counts = sub_df[label_column].value_counts(dropna=False)
        purity_sum += float(counts.iloc[0]) if not counts.empty else 0.0
    return purity_sum / float(total)


def mean_within_cluster_similarity_from_labels(similarity: np.ndarray, labels: np.ndarray) -> float:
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


def mean_nearest_cluster_similarity_from_labels(similarity: np.ndarray, labels: np.ndarray) -> float:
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


def cluster_count_preference_score(n_clusters: int) -> float:
    if 6 <= n_clusters <= 12:
        return 1.0
    if 4 <= n_clusters <= 5 or 13 <= n_clusters <= 15:
        return 0.65
    if n_clusters == 3 or 16 <= n_clusters <= 18:
        return 0.25
    if 19 <= n_clusters <= 30:
        return 0.08
    if n_clusters >= 1:
        return 0.0
    return 0.0


def candidate_hdbscan_configs(n_samples: int) -> List[Tuple[int, int]]:
    configs: List[Tuple[int, int]] = []
    max_cluster_size = max(2, n_samples - 1)
    if n_samples >= 5000:
        candidate_pairs = [
            (50, 12),
            (65, 14),
            (80, 16),
            (100, 20),
            (125, 25),
            (160, 30),
        ]
    elif n_samples >= 2000:
        candidate_pairs = [
            (30, 8),
            (40, 10),
            (50, 12),
            (65, 14),
            (80, 16),
        ]
    elif n_samples >= 800:
        candidate_pairs = [
            (20, 5),
            (25, 8),
            (30, 8),
            (40, 10),
            (50, 12),
        ]
    else:
        candidate_pairs = [
            (8, 1),
            (10, 2),
            (12, 3),
            (15, 3),
            (18, 4),
            (20, 5),
            (25, 8),
            (30, 8),
            (40, 10),
        ]
    for cluster_size, min_samples in candidate_pairs:
        cluster_size = max(2, min(cluster_size, max_cluster_size))
        min_samples = max(1, min(min_samples, cluster_size - 1))
        config = (cluster_size, min_samples)
        if config not in configs:
            configs.append(config)
    return configs


def cluster_similarity_thresholds(similarity: np.ndarray, labels: np.ndarray) -> Dict[int, float]:
    thresholds: Dict[int, float] = {}
    for cluster_label in sorted(set(labels.tolist()) - {-1}):
        idxs = np.flatnonzero(labels == cluster_label)
        if len(idxs) < 2:
            thresholds[int(cluster_label)] = 0.0
            continue
        block = similarity[np.ix_(idxs, idxs)]
        tri = block[np.triu_indices_from(block, k=1)]
        if tri.size == 0:
            thresholds[int(cluster_label)] = 0.0
            continue
        quantile = float(np.quantile(tri, 0.10))
        thresholds[int(cluster_label)] = min(0.95, max(0.15, quantile * 0.85))
    return thresholds


def refine_hdbscan_labels(
    clusterer: Any,
    cluster_space: np.ndarray,
    similarity: np.ndarray,
    labels: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    final_labels = labels.astype(int).copy()
    confidence = np.clip(np.asarray(clusterer.probabilities_, dtype=np.float32), 0.0, 1.0)
    assignment_stage = np.where(final_labels == -1, "noise", "core").astype(object)
    noise_indices = np.flatnonzero(final_labels == -1)
    if len(noise_indices) == 0:
        return final_labels, confidence, assignment_stage.astype(str), 0

    cluster_thresholds = cluster_similarity_thresholds(similarity, labels)
    top_k = min(7, max(3, int(np.sqrt(len(labels)))))
    reassigned = 0
    try:
        import hdbscan

        predicted_labels, strengths = hdbscan.approximate_predict(clusterer, cluster_space[noise_indices])
        predicted_labels = predicted_labels.astype(int)
        strengths = np.asarray(strengths, dtype=np.float32)
        for local_pos, idx in enumerate(noise_indices):
            predicted_label = int(predicted_labels[local_pos])
            if predicted_label == -1:
                continue

            order = np.argsort(-similarity[idx])
            order = [int(j) for j in order if int(j) != int(idx)][:top_k]
            neighbor_labels = labels[order] if order else np.asarray([], dtype=int)
            same_cluster_support = float(np.mean(neighbor_labels == predicted_label)) if len(neighbor_labels) else 0.0
            clustered_neighbor_fraction = float(np.mean(neighbor_labels != -1)) if len(neighbor_labels) else 0.0
            cluster_member_indices = np.flatnonzero(labels == predicted_label)
            if len(cluster_member_indices) == 0:
                continue
            nearest_cluster_similarity = float(np.max(similarity[idx, cluster_member_indices]))
            strength = float(strengths[local_pos])
            similarity_threshold = cluster_thresholds.get(predicted_label, 0.15)
            if (
                strength >= 0.22
                and nearest_cluster_similarity >= similarity_threshold
                and (
                    same_cluster_support >= 0.29
                    or (strength >= 0.45 and clustered_neighbor_fraction >= 0.50)
                )
            ):
                final_labels[idx] = predicted_label
                confidence[idx] = strength
                assignment_stage[idx] = "border_reassigned"
                reassigned += 1
    except Exception as exc:
        logger.warning("Border-point reassignment was skipped because approximate prediction failed. Reason: %s", exc)

    return final_labels, confidence, assignment_stage.astype(str), reassigned


def evaluate_cluster_candidate(
    df: pd.DataFrame,
    cluster_space: np.ndarray,
    similarity: np.ndarray,
    labels: np.ndarray,
) -> Dict[str, float]:
    clustered_mask = labels != -1
    n_clustered = int(np.sum(clustered_mask))
    n_clusters = len(set(labels.tolist()) - {-1})
    if n_clustered > 0:
        non_noise_sizes = pd.Series(labels[clustered_mask]).value_counts()
        largest_cluster_fraction = float(non_noise_sizes.iloc[0] / n_clustered)
    else:
        largest_cluster_fraction = 1.0

    if n_clustered >= 3 and len(set(labels[clustered_mask].tolist())) >= 2:
        silhouette = float(silhouette_score(cluster_space[clustered_mask], labels[clustered_mask], metric="euclidean"))
    else:
        silhouette = 0.0
    similarity_gap = (
        mean_within_cluster_similarity_from_labels(similarity, labels)
        - mean_nearest_cluster_similarity_from_labels(similarity, labels)
    )
    family_purity = weighted_cluster_purity_from_labels(df, labels, "electrolyte_family")
    role_purity = weighted_cluster_purity_from_labels(
        df.assign(primary_role=primary_role_series(df["roles"])),
        labels,
        "primary_role",
    )
    if n_clustered >= 3 and n_clusters >= 2:
        family_nmi = float(
            normalized_mutual_info_score(
                df.loc[clustered_mask, "electrolyte_family"],
                labels[clustered_mask],
            )
        )
    else:
        family_nmi = 0.0
    clustered_fraction = float(np.mean(clustered_mask))
    balance = 1.0 - largest_cluster_fraction
    score = (
        0.18 * clustered_fraction
        + 0.18 * max(silhouette, 0.0)
        + 0.12 * max(similarity_gap, 0.0)
        + 0.14 * balance
        + 0.12 * cluster_count_preference_score(n_clusters)
        + 0.16 * family_purity
        + 0.10 * family_nmi
    )
    return {
        "score": score,
        "n_clusters": float(n_clusters),
        "clustered_fraction": clustered_fraction,
        "largest_cluster_fraction": largest_cluster_fraction,
        "silhouette": silhouette,
        "cluster_similarity_gap": similarity_gap,
        "family_purity": family_purity,
        "role_purity": role_purity,
        "family_nmi": family_nmi,
    }


def cluster_features_hdbscan(
    df: pd.DataFrame,
    features: np.ndarray,
    similarity: np.ndarray,
    n_clusters: int,
    use_hdbscan: bool,
    metric: str = "euclidean",
    use_umap: bool = False,
    max_hdbscan_clusters: int = 30,
) -> ClusterAssignmentArtifacts:
    if len(features) < 3:
        labels = np.zeros((len(features),), dtype=int)
        confidence = np.ones((len(features),), dtype=np.float32)
        stage = np.asarray(["core"] * len(features), dtype=str)
        return ClusterAssignmentArtifacts(
            labels=labels,
            method="single_cluster",
            confidence=confidence,
            assignment_stage=stage,
            cluster_space_method="original",
            cluster_space_metric=metric,
            tuning_notes="dataset_too_small_for_density_clustering",
        )

    cluster_spaces = build_cluster_space(
        features=features,
        metric=metric,
        use_umap=use_umap,
    )
    if use_hdbscan:
        try:
            import hdbscan

            best_artifacts: ClusterAssignmentArtifacts | None = None
            best_score = -1.0
            best_notes = ""
            failed_candidates: List[str] = []
            for cluster_space, cluster_space_method, cluster_space_metric in cluster_spaces:
                for min_cluster_size, min_samples in candidate_hdbscan_configs(len(cluster_space)):
                    try:
                        clusterer = hdbscan.HDBSCAN(
                            min_cluster_size=min_cluster_size,
                            min_samples=min_samples,
                            metric=cluster_space_metric,
                            prediction_data=True,
                            cluster_selection_method="eom",
                        )
                        hard_labels = clusterer.fit_predict(cluster_space).astype(int)
                    except Exception as exc:
                        failed_candidates.append(
                            f"{cluster_space_method}:{cluster_space_metric}:"
                            f"{min_cluster_size}/{min_samples}:{type(exc).__name__}"
                        )
                        continue
                    n_clusters_found = len(set(hard_labels.tolist()) - {-1})
                    n_noise = int(np.sum(hard_labels == -1))
                    if n_clusters_found == 0 or n_noise >= int(0.95 * len(cluster_space)):
                        continue
                    if int(max_hdbscan_clusters) > 0 and n_clusters_found > int(max_hdbscan_clusters):
                        continue

                    try:
                        refined_labels, confidence, assignment_stage, reassigned = refine_hdbscan_labels(
                            clusterer=clusterer,
                            cluster_space=cluster_space,
                            similarity=similarity,
                            labels=hard_labels,
                        )
                    except Exception as exc:
                        failed_candidates.append(
                            f"{cluster_space_method}:{cluster_space_metric}:"
                            f"{min_cluster_size}/{min_samples}:refine_{type(exc).__name__}"
                        )
                        continue
                    metrics = evaluate_cluster_candidate(
                        df=df,
                        cluster_space=cluster_space,
                        similarity=similarity,
                        labels=refined_labels,
                    )
                    notes = (
                        f"cluster_space:{cluster_space_method};"
                        f"cluster_metric:{cluster_space_metric};"
                        f"min_cluster_size:{min_cluster_size};"
                        f"min_samples:{min_samples};"
                        f"reassigned_border_points:{reassigned};"
                        f"candidate_score:{metrics['score']:.3f};"
                        f"family_purity:{metrics['family_purity']:.3f};"
                        f"role_purity:{metrics['role_purity']:.3f};"
                        f"family_nmi:{metrics['family_nmi']:.3f}"
                    )
                    if metrics["score"] > best_score:
                        best_score = metrics["score"]
                        best_notes = notes
                        if failed_candidates:
                            best_notes = (
                                f"{best_notes};skipped_failed_hdbscan_candidates:"
                                f"{min(len(failed_candidates), 99)}"
                            )
                        best_artifacts = ClusterAssignmentArtifacts(
                            labels=refined_labels,
                            method="hdbscan_refined",
                            confidence=confidence,
                            assignment_stage=assignment_stage,
                            cluster_space_method=cluster_space_method,
                            cluster_space_metric=cluster_space_metric,
                            tuning_notes=best_notes,
                        )
            if best_artifacts is not None:
                return best_artifacts
            logger.warning(
                "HDBSCAN candidate search did not produce a usable clustering; falling back to agglomerative clustering."
            )
        except Exception as exc:
            logger.warning("HDBSCAN is unavailable; falling back to agglomerative clustering. Reason: %s", exc)

    cluster_space, cluster_space_method, cluster_space_metric = cluster_spaces[0]
    labels, method = cluster_features(cluster_space, n_clusters=n_clusters, metric=cluster_space_metric)
    confidence = np.ones((len(labels),), dtype=np.float32)
    assignment_stage = np.asarray(["fallback_clustered"] * len(labels), dtype=str)
    return ClusterAssignmentArtifacts(
        labels=labels.astype(int),
        method=method,
        confidence=confidence,
        assignment_stage=assignment_stage,
        cluster_space_method=cluster_space_method,
        cluster_space_metric=cluster_space_metric,
        tuning_notes=f"cluster_space:{cluster_space_method};cluster_metric:{cluster_space_metric}",
    )


def top_neighbors_from_similarity(similarity: np.ndarray, top_k: int = 5) -> List[List[int]]:
    neighbors: List[List[int]] = []
    for i in range(similarity.shape[0]):
        order = np.argsort(-similarity[i])
        order = [int(j) for j in order if int(j) != i][:top_k]
        neighbors.append(order)
    return neighbors


def compute_local_density_scores(similarity: np.ndarray, top_k: int = 5) -> np.ndarray:
    rows: List[float] = []
    for i in range(similarity.shape[0]):
        order = np.argsort(-similarity[i])
        values = [float(similarity[i, j]) for j in order if int(j) != i][:top_k]
        rows.append(float(np.mean(values)) if values else 0.0)
    return np.asarray(rows, dtype=np.float32)


def normalize_to_percentile(values: np.ndarray) -> np.ndarray:
    if len(values) == 0:
        return values
    order = np.argsort(values)
    ranks = np.empty_like(order, dtype=np.float32)
    ranks[order] = np.arange(len(values), dtype=np.float32)
    if len(values) == 1:
        return np.zeros((1,), dtype=np.float32)
    return ranks / float(len(values) - 1)


def flatten_role_counts(series: pd.Series) -> Dict[str, int]:
    counts = (
        series.str.split(";")
        .explode()
        .replace("", np.nan)
        .dropna()
        .value_counts()
        .to_dict()
    )
    return {str(k): int(v) for k, v in counts.items()}


def summarize_top_counts(counts: Dict[str, int], top_n: int = 3) -> str:
    if not counts:
        return ""
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:top_n]
    return "; ".join(f"{name}:{count}" for name, count in ordered)
def build_neighbor_table(
    df: pd.DataFrame,
    similarity: np.ndarray,
    neighbor_indices: List[List[int]],
    method_name: str,
) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for i, idxs in enumerate(neighbor_indices):
        source = df.iloc[i]
        for rank, neighbor_idx in enumerate(idxs, start=1):
            neighbor = df.iloc[neighbor_idx]
            rows.append(
                {
                    "method": method_name,
                    "analysis_id": source["analysis_id"],
                    "neighbor_rank": rank,
                    "neighbor_analysis_id": neighbor["analysis_id"],
                    "neighbor_name": neighbor["name"],
                    "neighbor_smiles": neighbor["smiles_canonical"],
                    "similarity": float(similarity[i, neighbor_idx]),
                }
            )
    return pd.DataFrame(rows)


def build_cluster_summary(df: pd.DataFrame, cluster_labels: np.ndarray) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    total = max(1, len(df))
    for cluster_label in sorted(np.unique(cluster_labels)):
        mask = cluster_labels == cluster_label
        cluster_df = df.loc[mask].copy()
        family_counts = cluster_df["electrolyte_family"].value_counts().to_dict()
        role_counts = flatten_role_counts(cluster_df["roles"])
        rows.append(
            {
                "cluster_label": int(cluster_label),
                "size": int(mask.sum()),
                "fraction": float(mask.sum() / total),
                "median_mw": float(cluster_df["mw"].median()),
                "median_n_fluorine": float(cluster_df["n_fluorine"].median()),
                "dominant_families": summarize_top_counts(
                    {str(k): int(v) for k, v in family_counts.items()}
                ),
                "dominant_roles": summarize_top_counts(role_counts),
            }
        )
    return pd.DataFrame(rows)


def build_cluster_assignment_summary(
    df: pd.DataFrame,
    cluster_labels: np.ndarray,
    cluster_confidence: np.ndarray,
    cluster_assignment_stage: np.ndarray,
) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    total = max(1, len(df))
    for cluster_label in sorted(np.unique(cluster_labels)):
        mask = cluster_labels == cluster_label
        cluster_df = df.loc[mask].copy()
        stages = pd.Series(cluster_assignment_stage[mask], dtype=str).value_counts().to_dict()
        rows.append(
            {
                "cluster_label": int(cluster_label),
                "size": int(mask.sum()),
                "fraction": float(mask.sum() / total),
                "mean_cluster_confidence": float(np.mean(cluster_confidence[mask])) if int(mask.sum()) else 0.0,
                "core_count": int(stages.get("core", 0)),
                "border_reassigned_count": int(stages.get("border_reassigned", 0)),
                "fallback_clustered_count": int(stages.get("fallback_clustered", 0)),
                "noise_count": int(stages.get("noise", 0)),
            }
        )
    return pd.DataFrame(rows)


def build_representative_table(
    df: pd.DataFrame,
    features: np.ndarray,
    similarity: np.ndarray,
    cluster_labels: np.ndarray,
    method_name: str,
    top_n: int,
) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for cluster_label in sorted(np.unique(cluster_labels)):
        if int(cluster_label) == -1:
            continue
        idxs = np.flatnonzero(cluster_labels == cluster_label)
        cluster_features = features[idxs]
        centroid = cluster_features.mean(axis=0, keepdims=True)
        distances = np.linalg.norm(cluster_features - centroid, axis=1)
        density = similarity[np.ix_(idxs, idxs)].mean(axis=1)
        order = sorted(
            range(len(idxs)),
            key=lambda pos: (
                float(distances[pos]),
                -float(density[pos]),
                -int(df.iloc[idxs[pos]]["doi_count"]),
                str(df.iloc[idxs[pos]]["analysis_id"]),
            ),
        )[:top_n]
        for rank, local_pos in enumerate(order, start=1):
            global_idx = int(idxs[local_pos])
            row = df.iloc[global_idx]
            rows.append(
                {
                    "method": method_name,
                    "cluster_label": int(cluster_label),
                    "representative_rank": rank,
                    "analysis_id": row["analysis_id"],
                    "name": row["name"],
                    "smiles_canonical": row["smiles_canonical"],
                    "electrolyte_family": row["electrolyte_family"],
                    "roles": row["roles"],
                    "doi_count": int(row["doi_count"]),
                    "distance_to_cluster_centroid": float(distances[local_pos]),
                    "mean_within_cluster_similarity": float(density[local_pos]),
                }
            )
    return pd.DataFrame(rows)


def plot_projection(
    df: pd.DataFrame,
    method_name: str,
    coords: np.ndarray,
    cluster_labels: np.ndarray,
    cluster_assignment_stage: np.ndarray,
    method_dir: Path,
) -> None:
    cluster_values = sorted(np.unique(cluster_labels))
    palette = plt.get_cmap("tab20", max(1, len(cluster_values)))
    color_map = {cluster: palette(i % palette.N) for i, cluster in enumerate(cluster_values)}
    color_map[-1] = (0.45, 0.47, 0.50, 0.78)

    fig, ax = plt.subplots(figsize=(8.0, 6.8), constrained_layout=True)
    ax.set_facecolor("white")
    for cluster in cluster_values:
        mask = cluster_labels == cluster
        if int(cluster) == -1:
            ax.scatter(
                coords[mask, 0],
                coords[mask, 1],
                s=28,
                alpha=0.64,
                label="noise",
                color=color_map[-1],
                edgecolors="none",
                rasterized=True,
            )
            continue

        core_mask = mask & (cluster_assignment_stage == "core")
        border_mask = mask & (cluster_assignment_stage == "border_reassigned")
        fallback_mask = mask & (cluster_assignment_stage == "fallback_clustered")
        label = f"cluster {int(cluster)}"
        if int(np.sum(core_mask)) > 0:
            ax.scatter(
                coords[core_mask, 0],
                coords[core_mask, 1],
                s=32,
                alpha=0.82,
                label=label,
                color=color_map.get(int(cluster), palette(0)),
                edgecolors="white",
                linewidths=0.35,
                rasterized=True,
            )
        if int(np.sum(border_mask)) > 0:
            ax.scatter(
                coords[border_mask, 0],
                coords[border_mask, 1],
                s=38,
                alpha=0.90,
                color=color_map.get(int(cluster), palette(0)),
                edgecolors="#222222",
                linewidths=0.45,
                rasterized=True,
            )
        if int(np.sum(fallback_mask)) > 0:
            ax.scatter(
                coords[fallback_mask, 0],
                coords[fallback_mask, 1],
                s=34,
                alpha=0.82,
                label=label if int(np.sum(core_mask)) == 0 else None,
                color=color_map.get(int(cluster), palette(0)),
                marker="s",
                edgecolors="white",
                linewidths=0.35,
                rasterized=True,
            )

    top_points = df.nlargest(min(8, len(df)), "doi_count")
    for _, row in top_points.iterrows():
        idx = int(df.index.get_loc(row.name))
        ax.annotate(
            row["analysis_id"],
            (float(coords[idx, 0]), float(coords[idx, 1])),
            fontsize=7.6,
            alpha=0.82,
            fontweight="bold",
        )

    ax.set_title(f"{method_name.upper()} Molecular Space Projection", loc="left", fontsize=13.5, fontweight="bold", pad=8)
    ax.set_xlabel("Component 1", fontsize=11)
    ax.set_ylabel("Component 2", fontsize=11)
    ax.tick_params(axis="both", labelsize=9.5, length=3.5, width=0.8)
    ax.grid(color="#D7DCE2", linewidth=0.6, alpha=0.72)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    if len(cluster_values) <= 12:
        ax.legend(loc="best", fontsize=8.5, title="Clusters", title_fontsize=9.5, frameon=True, framealpha=0.92)
    fig.savefig(resolve_windows_path(method_dir / f"{method_name}_projection.png"), dpi=320)
    plt.close(fig)


def build_relative_prefix(output_dir: Path, method_dir: Path, method_name: str) -> str:
    return str((method_dir / method_name).relative_to(output_dir).as_posix())


def save_method_outputs(
    df: pd.DataFrame,
    features: np.ndarray,
    similarity: np.ndarray,
    method_name: str,
    analysis_metric: str,
    output_dir: Path,
    use_tsne: bool,
    use_umap: bool,
    use_hdbscan: bool,
    cluster_k: int,
    neighbors_k: int,
    representatives_per_cluster: int,
    max_hdbscan_clusters: int,
    notes: str = "",
) -> SpaceMethodArtifacts:
    method_dir = output_dir / method_name
    ensure_dir(method_dir)

    coords, reduction_method = try_reduce_to_2d(
        features,
        use_tsne=use_tsne,
        use_umap=use_umap,
        metric=analysis_metric,
    )
    cluster_artifacts = cluster_features_hdbscan(
        df=df,
        features=features,
        similarity=similarity,
        n_clusters=cluster_k,
        use_hdbscan=use_hdbscan,
        metric=analysis_metric,
        use_umap=use_umap,
        max_hdbscan_clusters=max_hdbscan_clusters,
    )
    cluster_labels = cluster_artifacts.labels
    cluster_method = cluster_artifacts.method
    neighbor_indices = top_neighbors_from_similarity(similarity, top_k=neighbors_k)
    local_density_scores = compute_local_density_scores(similarity, top_k=neighbors_k)

    out_df = df.copy()
    out_df["x"] = coords[:, 0]
    out_df["y"] = coords[:, 1]
    out_df["cluster_label"] = cluster_labels
    out_df["cluster_confidence"] = cluster_artifacts.confidence
    out_df["cluster_assignment_stage"] = cluster_artifacts.assignment_stage
    out_df["local_density_score"] = local_density_scores
    out_df["top_neighbor_ids"] = [
        ";".join(df.iloc[idxs]["analysis_id"].tolist()) for idxs in neighbor_indices
    ]

    cluster_summary_df = build_cluster_summary(df, cluster_labels)
    cluster_assignment_summary_df = build_cluster_assignment_summary(
        df=df,
        cluster_labels=cluster_labels,
        cluster_confidence=cluster_artifacts.confidence,
        cluster_assignment_stage=cluster_artifacts.assignment_stage,
    )
    representative_df = build_representative_table(
        df=df,
        features=features,
        similarity=similarity,
        cluster_labels=cluster_labels,
        method_name=method_name,
        top_n=representatives_per_cluster,
    )
    neighbor_df = build_neighbor_table(
        df=df,
        similarity=similarity,
        neighbor_indices=neighbor_indices,
        method_name=method_name,
    )

    save_dataframe(out_df, method_dir / f"{method_name}_projection.csv")
    save_dataframe(cluster_summary_df, method_dir / f"{method_name}_cluster_summary.csv")
    save_dataframe(
        cluster_assignment_summary_df,
        method_dir / f"{method_name}_cluster_assignment_summary.csv",
    )
    save_dataframe(representative_df, method_dir / f"{method_name}_representatives.csv")
    save_dataframe(neighbor_df, method_dir / f"{method_name}_neighbors.csv")
    np.save(resolve_windows_path(method_dir / f"{method_name}_features.npy"), features)
    np.save(resolve_windows_path(method_dir / f"{method_name}_similarity.npy"), similarity)
    plot_projection(
        df=df,
        method_name=method_name,
        coords=coords,
        cluster_labels=cluster_labels,
        cluster_assignment_stage=cluster_artifacts.assignment_stage,
        method_dir=method_dir,
    )

    unique_clusters = sorted(set(int(value) for value in cluster_labels.tolist() if int(value) != -1))
    n_noise = int(np.sum(cluster_labels == -1))
    result = SpaceMethodResult(
        name=method_name,
        feature_dim=int(features.shape[1]),
        n_molecules=int(features.shape[0]),
        reduction_method=reduction_method,
        cluster_method=cluster_method,
        artifact_prefix=build_relative_prefix(output_dir, method_dir, method_name),
        n_clusters=len(unique_clusters),
        n_noise=n_noise,
        notes=";".join(
            value
            for value in [notes, cluster_artifacts.tuning_notes]
            if value
        ),
    )
    return SpaceMethodArtifacts(
        result=result,
        cluster_labels=cluster_labels,
        neighbor_indices=neighbor_indices,
        local_density_scores=local_density_scores,
        cluster_confidence=cluster_artifacts.confidence,
        cluster_assignment_stage=cluster_artifacts.assignment_stage,
    )


def resolve_torch_device(requested: str) -> str:
    try:
        import torch
    except Exception:
        return "cpu"

    if requested == "cpu":
        return "cpu"
    if requested == "cuda":
        if torch.cuda.is_available():
            return "cuda"
        raise RuntimeError("CUDA was requested but torch.cuda.is_available() is False.")
    return "cuda" if torch.cuda.is_available() else "cpu"


def load_hf_components(model_name: str, offline: bool):
    from transformers import AutoModel, AutoTokenizer

    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

    def load_model(local_files_only: bool):
        try:
            return AutoModel.from_pretrained(
                model_name,
                local_files_only=local_files_only,
                add_pooling_layer=False,
            )
        except TypeError:
            return AutoModel.from_pretrained(model_name, local_files_only=local_files_only)

    if offline:
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        os.environ["HF_HUB_OFFLINE"] = "1"
        tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=True)
        model = load_model(local_files_only=True)
        return tokenizer, model

    try:
        tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=True)
        model = load_model(local_files_only=True)
        logger.info("Loaded %s from the local HuggingFace cache.", model_name)
        return tokenizer, model
    except Exception:
        logger.info("Local HuggingFace cache miss for %s; attempting network download.", model_name)
        tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=False)
        model = load_model(local_files_only=False)
        return tokenizer, model


def pool_transformer_hidden(
    hidden,
    attention_mask,
    pooling: str,
):
    if pooling == "cls":
        return hidden[:, 0, :]
    mask = attention_mask.unsqueeze(-1)
    return (hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1)


SMILES_TRANSFORMER_TOKEN_PATTERN = re.compile(
    r"(\[[^\]]+]|Br?|Cl?|Si|Se|Na|Li|Mg|Ca|Al|Sn|Zn|Fe|Cu|Mn|Hg|Pb|Bi|Ag|Au|Pt|Pd|Ni|Co|Cr|"
    r"N|O|S|P|F|I|B|b|c|n|o|s|p|\(|\)|\.|=|#|-|\+|\\|/|:|~|@|\?|>>?|\*|\$|%[0-9]{2}|[0-9])"
)


def _load_local_module(module_name: str, module_path: Path):
    module_dir = str(module_path.parent.resolve())
    if module_dir not in sys.path:
        sys.path.insert(0, module_dir)
    existing = sys.modules.get(module_name)
    if existing is not None and Path(getattr(existing, "__file__", "")).resolve() == module_path.resolve():
        return existing

    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load helper module {module_name} from {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def _ensure_smiles_transformer_import_shims(helper_dir: Path) -> None:
    module_dir = str(helper_dir.resolve())
    if module_dir not in sys.path:
        sys.path.insert(0, module_dir)

    dataset_path = helper_dir / "dataset.py"
    if not dataset_path.exists():
        dataset_module = types.ModuleType("dataset")

        class Seq2seqDataset:  # pragma: no cover - training-only dependency shim
            def __init__(self, *args, **kwargs):
                raise RuntimeError(
                    "Seq2seqDataset is a training-only helper and is not available in the local "
                    "SMILES Transformer runtime shim."
                )

        dataset_module.Seq2seqDataset = Seq2seqDataset
        sys.modules["dataset"] = dataset_module


def _resolve_smiles_transformer_helper_dir(model_path: Path) -> Path:
    candidates = [
        model_path,
        model_path / "smiles_transformer",
        THIRD_PARTY_DIR / "smiles_transformer_src" / "smiles-transformer-master" / "smiles_transformer",
    ]
    required = ["build_vocab.py", "pretrain_trfm.py"]
    for candidate in candidates:
        if candidate.exists() and all((candidate / filename).exists() for filename in required):
            return candidate.resolve()
    raise RuntimeError(
        "SMILES Transformer helper files were not found. Expected build_vocab.py and pretrain_trfm.py under "
        f"{model_path} or {model_path / 'smiles_transformer'}, or the legacy third_party helper directory."
    )


def _split_smiles_transformer(smiles: str) -> List[str]:
    tokens = SMILES_TRANSFORMER_TOKEN_PATTERN.findall(smiles)
    if not tokens or "".join(tokens) != smiles:
        return list(smiles)
    return tokens


def compute_smiles_lm_features(
    smiles_list: List[str],
    model_name: str,
    embedding_file: str | None,
    device: str,
    batch_size: int,
    offline_models: bool,
    pooling: str,
) -> Tuple[np.ndarray, str]:
    if embedding_file:
        arr = np.load(embedding_file)
        if arr.shape[0] != len(smiles_list):
            raise ValueError("Precomputed SMILES embedding count does not match molecule count.")
        return l2_normalize_rows(arr.astype(np.float32)), f"loaded_precomputed:{Path(embedding_file).name}"

    try:
        import torch
    except Exception as exc:
        raise RuntimeError(
            "transformers inference requires torch. Provide --smiles-embedding-file or install torch."
        ) from exc

    try:
        tokenizer, model = load_hf_components(model_name=model_name, offline=offline_models)
    except Exception as exc:
        raise RuntimeError(
            f"Unable to load SMILES model {model_name}. "
            "Provide --smiles-embedding-file or ensure the model is cached/downloadable."
        ) from exc

    actual_device = resolve_torch_device(device)
    model = model.to(actual_device)
    model.eval()
    effective_batch_size = batch_size if batch_size > 0 else (64 if actual_device == "cuda" else 24)

    outputs: List[np.ndarray] = []
    with torch.no_grad():
        for start in range(0, len(smiles_list), effective_batch_size):
            batch = smiles_list[start : start + effective_batch_size]
            if start == 0 or start % (effective_batch_size * 5) == 0:
                logger.info(
                    "SMILES LM embedding progress: %d/%d molecules processed on %s.",
                    start,
                    len(smiles_list),
                    actual_device,
                )
            encoded = tokenizer(
                batch,
                return_tensors="pt",
                truncation=True,
                padding=True,
                max_length=128,
            )
            encoded = {key: value.to(actual_device) for key, value in encoded.items()}
            hidden = model(**encoded).last_hidden_state
            pooled = pool_transformer_hidden(
                hidden=hidden,
                attention_mask=encoded["attention_mask"],
                pooling=pooling,
            )
            outputs.extend(pooled.detach().cpu().numpy().astype(np.float32))

    return (
        l2_normalize_rows(np.vstack(outputs)),
        f"inference_device:{actual_device};pooling:{pooling}",
    )


def compute_smiles_transformer_features(
    smiles_list: List[str],
    model_dir: str,
    device: str,
    batch_size: int,
) -> Tuple[np.ndarray, str]:
    try:
        import torch
    except Exception as exc:
        raise RuntimeError("SMILES Transformer inference requires torch.") from exc

    model_path = Path(model_dir).resolve()
    weights_path = model_path / "trfm_12_23000.pkl"
    vocab_path = model_path / "vocab.pkl"
    if not weights_path.exists():
        raise RuntimeError(f"SMILES Transformer weights not found: {weights_path}")
    if not vocab_path.exists():
        raise RuntimeError(f"SMILES Transformer vocab not found: {vocab_path}")
    helper_dir = _resolve_smiles_transformer_helper_dir(model_path)
    _ensure_smiles_transformer_import_shims(helper_dir)
    build_vocab_module = _load_local_module("build_vocab", helper_dir / "build_vocab.py")
    pretrain_module = _load_local_module("pretrain_trfm", helper_dir / "pretrain_trfm.py")
    WordVocab = build_vocab_module.WordVocab
    TrfmSeq2seq = pretrain_module.TrfmSeq2seq

    try:
        import __main__

        setattr(__main__, "WordVocab", WordVocab)
        vocab = WordVocab.load_vocab(str(vocab_path))
    except Exception:
        vocab_content_path = model_path / "vocab_content.txt"
        if not vocab_content_path.exists():
            raise RuntimeError(
                "Unable to unpickle SMILES Transformer vocab.pkl and vocab_content.txt is missing."
            )
        vocab_tokens = [
            line.strip()
            for line in vocab_content_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        vocab = WordVocab([[]], max_size=None, min_freq=1)
        vocab.itos = vocab_tokens
        vocab.vocab_rerank()

    actual_device = resolve_torch_device(device)
    effective_batch_size = batch_size if batch_size > 0 else (64 if actual_device == "cuda" else 24)

    model = TrfmSeq2seq(len(vocab), 256, len(vocab), 4)
    try:
        state_dict = torch.load(weights_path, map_location="cpu", weights_only=True)
    except TypeError:
        state_dict = torch.load(weights_path, map_location="cpu")
    model.load_state_dict(state_dict)
    model = model.to(actual_device)
    model.eval()

    seq_len = 220
    outputs: List[np.ndarray] = []
    with torch.no_grad():
        for start in range(0, len(smiles_list), effective_batch_size):
            batch = smiles_list[start : start + effective_batch_size]
            if start == 0 or start % (effective_batch_size * 5) == 0:
                logger.info(
                    "SMILES Transformer progress: %d/%d molecules processed on %s.",
                    start,
                    len(smiles_list),
                    actual_device,
                )

            encoded_rows: List[List[int]] = []
            for smiles in batch:
                tokens = _split_smiles_transformer(smiles)
                tokens = tokens[: seq_len - 2]
                content = [vocab.stoi.get(token, vocab.unk_index) for token in tokens]
                row = [vocab.sos_index] + content + [vocab.eos_index]
                row.extend([vocab.pad_index] * (seq_len - len(row)))
                encoded_rows.append(row)

            src = torch.tensor(encoded_rows, dtype=torch.long, device=actual_device).transpose(0, 1)
            embedded = model.embed(src)
            embedded = model.pe(embedded)

            output = embedded
            for layer_idx in range(model.trfm.encoder.num_layers - 1):
                output = model.trfm.encoder.layers[layer_idx](output, None)
            penultimate = output
            output = model.trfm.encoder.layers[-1](output, None)
            if model.trfm.encoder.norm:
                output = model.trfm.encoder.norm(output)

            pooled = torch.cat(
                [
                    output.mean(dim=0),
                    output.max(dim=0).values,
                    output[0, :, :],
                    penultimate[0, :, :],
                ],
                dim=1,
            )
            outputs.extend(pooled.detach().cpu().numpy().astype(np.float32))

    return (
        l2_normalize_rows(np.vstack(outputs)),
        f"smiles_transformer:device:{actual_device};weights:{weights_path.name}",
    )


def atom_feature_vector(atom: Chem.Atom) -> np.ndarray:
    features: List[float] = [
        atom.GetAtomicNum() / 100.0,
        atom.GetTotalDegree() / 6.0,
        atom.GetTotalValence() / 8.0,
        atom.GetTotalNumHs(includeNeighbors=True) / 4.0,
        atom.GetFormalCharge() / 4.0,
        atom.GetMass() / 200.0,
        float(atom.GetIsAromatic()),
        float(atom.IsInRing()),
    ]
    features.extend(float(atom.GetSymbol() == symbol) for symbol in GRAPH_ELEMENTS)
    features.extend(float(atom.GetHybridization() == hybridization) for hybridization in GRAPH_HYBRIDIZATIONS)
    return np.asarray(features, dtype=np.float32)


def bond_feature_vector(bond: Chem.Bond) -> np.ndarray:
    features: List[float] = []
    features.extend(float(bond.GetBondType() == bond_type) for bond_type in GRAPH_BOND_TYPES)
    features.extend(
        [
            float(bond.GetIsConjugated()),
            float(bond.IsInRing()),
            float(bond.GetStereo() == Chem.rdchem.BondStereo.STEREOZ),
            float(bond.GetStereo() == Chem.rdchem.BondStereo.STEREOE),
        ]
    )
    return np.asarray(features, dtype=np.float32)


def smiles_to_graph_arrays(smiles: str) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError(f"Invalid SMILES for graph encoding: {smiles}")

    node_features = np.vstack([atom_feature_vector(atom) for atom in mol.GetAtoms()]).astype(np.float32)
    bond_dim = len(bond_feature_vector(mol.GetBonds()[0])) if mol.GetNumBonds() else 8

    edge_pairs: List[Tuple[int, int]] = []
    edge_features: List[np.ndarray] = []
    for bond in mol.GetBonds():
        begin = int(bond.GetBeginAtomIdx())
        end = int(bond.GetEndAtomIdx())
        feat = bond_feature_vector(bond)
        edge_pairs.extend([(begin, end), (end, begin)])
        edge_features.extend([feat, feat])

    if edge_pairs:
        edge_index = np.asarray(edge_pairs, dtype=np.int32)
        edge_attr = np.vstack(edge_features).astype(np.float32)
    else:
        edge_index = np.zeros((0, 2), dtype=np.int32)
        edge_attr = np.zeros((0, bond_dim), dtype=np.float32)
    return node_features, edge_index, edge_attr


def fixed_projection_matrix(in_dim: int, out_dim: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    matrix = rng.normal(loc=0.0, scale=1.0 / max(1.0, np.sqrt(in_dim)), size=(in_dim, out_dim))
    return matrix.astype(np.float32)


def pool_node_states(node_states: np.ndarray) -> np.ndarray:
    return np.concatenate(
        [
            node_states.mean(axis=0),
            node_states.max(axis=0),
            node_states.std(axis=0),
        ]
    ).astype(np.float32)


def compute_local_mpnn_features(
    smiles_list: List[str],
    hidden_dim: int = 96,
    n_layers: int = 3,
) -> np.ndarray:
    projections: Dict[Tuple[int, int], np.ndarray] = {}
    graph_embeddings: List[np.ndarray] = []

    for mol_idx, smiles in enumerate(smiles_list):
        if mol_idx == 0 or mol_idx % 100 == 0:
            logger.info("Local graph embedding progress: %d/%d molecules processed.", mol_idx, len(smiles_list))

        node_features, edge_index, edge_attr = smiles_to_graph_arrays(smiles)
        h = node_features
        pooled_layers = [pool_node_states(h)]
        bond_dim = edge_attr.shape[1] if edge_attr.size else 8

        for layer in range(n_layers):
            agg_neighbors = np.zeros_like(h)
            agg_bonds = np.zeros((h.shape[0], bond_dim), dtype=np.float32)
            counts = np.zeros((h.shape[0], 1), dtype=np.float32)

            for edge_pos in range(edge_index.shape[0]):
                src = int(edge_index[edge_pos, 0])
                dst = int(edge_index[edge_pos, 1])
                agg_neighbors[dst] += h[src]
                if edge_attr.size:
                    agg_bonds[dst] += edge_attr[edge_pos]
                counts[dst, 0] += 1.0

            divisor = np.clip(counts, 1.0, None)
            agg_neighbors = agg_neighbors / divisor
            agg_bonds = agg_bonds / divisor

            combined = np.concatenate(
                [h, agg_neighbors, agg_bonds, np.abs(h - agg_neighbors)],
                axis=1,
            ).astype(np.float32)
            key = (combined.shape[1], layer)
            if key not in projections:
                projections[key] = fixed_projection_matrix(combined.shape[1], hidden_dim, seed=2026 + layer)
            h = np.tanh(combined @ projections[key]).astype(np.float32)
            pooled_layers.append(pool_node_states(h))

        graph_embeddings.append(np.concatenate(pooled_layers).astype(np.float32))

    return np.vstack(graph_embeddings)


def compute_mhg_ged_features(
    smiles_list: List[str],
    model_dir: str,
    source_dir: str,
    device: str,
) -> Tuple[np.ndarray, str]:
    try:
        import torch
        from torch_geometric.utils.smiles import from_smiles
    except Exception as exc:
        raise RuntimeError(
            "MHG-GED inference requires torch and torch-geometric."
        ) from exc

    source_root = Path(source_dir).resolve()
    weights_path = Path(model_dir).resolve() / "pytorch_model.bin"
    if not source_root.exists():
        raise RuntimeError(f"MHG-GED source directory not found: {source_root}")
    if not weights_path.exists():
        raise RuntimeError(f"MHG-GED weight file not found: {weights_path}")

    source_root_str = str(source_root)
    if source_root_str not in sys.path:
        sys.path.insert(0, source_root_str)

    from mhg_model.load import PretrainedModelWrapper

    actual_device = resolve_torch_device(device)
    with weights_path.open("rb") as f:
        model_dict = torch.load(f, map_location="cpu", weights_only=False)
    wrapper = PretrainedModelWrapper(model_dict).to(actual_device)

    outputs: List[np.ndarray] = []
    with torch.no_grad():
        for mol_idx, smiles in enumerate(smiles_list):
            if mol_idx == 0 or mol_idx % 50 == 0:
                logger.info(
                    "MHG-GED graph embedding progress: %d/%d molecules processed on %s.",
                    mol_idx,
                    len(smiles_list),
                    actual_device,
                )
            graph = from_smiles(smiles).to(actual_device)
            if not hasattr(graph, "batch") or graph.batch is None:
                graph.batch = torch.zeros(graph.x.size(0), dtype=torch.long, device=actual_device)
            embedding = wrapper.model.graph_embed(graph.x, graph.edge_index, graph.edge_attr, graph.batch)
            outputs.append(embedding[0].detach().cpu().numpy().astype(np.float32))

    return (
        l2_normalize_rows(np.vstack(outputs)),
        f"mhg_ged:pretrained_graph_autoencoder;device:{actual_device}",
    )


def compute_grover_features(
    smiles_list: List[str],
    cache_dir: str,
    source_dir: str,
    device: str,
    batch_size: int = 32,
) -> Tuple[np.ndarray, str]:
    try:
        import torch
    except Exception as exc:
        raise RuntimeError("GROVER inference requires torch.") from exc

    source_root = Path(source_dir).resolve()
    cache_root = Path(cache_dir).resolve()
    if not source_root.exists():
        raise RuntimeError(f"GROVER source directory not found: {source_root}")
    cache_root.mkdir(parents=True, exist_ok=True)

    source_root_str = str(source_root)
    if source_root_str not in sys.path:
        sys.path.insert(0, source_root_str)

    os.environ["HUGGINGMOLECULES_CACHE"] = str(cache_root)

    from huggingmolecules import GroverConfig, GroverFeaturizer, GroverModel

    config = GroverConfig.from_pretrained("grover_base")
    featurizer = GroverFeaturizer.from_pretrained("grover_base")
    model = GroverModel.from_pretrained("grover_base", config=config)

    actual_device = resolve_torch_device(device)
    model = model.to(actual_device)
    model.eval()

    effective_batch_size = max(1, batch_size)
    outputs: List[np.ndarray] = []
    with torch.no_grad():
        for start in range(0, len(smiles_list), effective_batch_size):
            batch_smiles = smiles_list[start : start + effective_batch_size]
            if start == 0 or start % (effective_batch_size * 5) == 0:
                logger.info(
                    "GROVER embedding progress: %d/%d molecules processed on %s.",
                    start,
                    len(smiles_list),
                    actual_device,
                )
            batch = featurizer(batch_smiles).to(actual_device)
            output = model.grover(batch)
            mol_atom_from_atom = model.readout(output["atom_from_atom"], batch.a_scope)
            mol_atom_from_bond = model.readout(output["atom_from_bond"], batch.a_scope)
            embedding = torch.cat([mol_atom_from_atom, mol_atom_from_bond], dim=1)
            outputs.extend(embedding.detach().cpu().numpy().astype(np.float32))

    return (
        l2_normalize_rows(np.vstack(outputs)),
        f"grover_base:huggingmolecules_pretrained;device:{actual_device}",
    )


def compute_gnn_features(
    smiles_list: List[str],
    embedding_file: str | None,
    graph_model: str,
    device: str,
    mhg_model_dir: str,
    mhg_source_dir: str,
    grover_cache_dir: str,
    grover_source_dir: str,
) -> Tuple[np.ndarray, str]:
    if embedding_file:
        arr = np.load(embedding_file)
        if arr.shape[0] != len(smiles_list):
            raise ValueError("Precomputed GNN embedding count does not match molecule count.")
        return l2_normalize_rows(arr.astype(np.float32)), f"loaded_precomputed:{Path(embedding_file).name}"

    if graph_model == "local_mpnn":
        return (
            l2_normalize_rows(compute_local_mpnn_features(smiles_list)),
            "local_mpnn:deterministic_untrained_message_passing",
        )
    if graph_model == "mhg_ged":
        return compute_mhg_ged_features(
            smiles_list=smiles_list,
            model_dir=mhg_model_dir,
            source_dir=mhg_source_dir,
            device=device,
        )
    if graph_model == "grover_base":
        actual_device = resolve_torch_device(device)
        return compute_grover_features(
            smiles_list=smiles_list,
            cache_dir=grover_cache_dir,
            source_dir=grover_source_dir,
            device=actual_device,
            batch_size=16 if actual_device == "cuda" else 8,
        )
    raise RuntimeError(f"Unsupported graph model backend: {graph_model}")


def build_method_summary(results: List[SpaceMethodResult]) -> Dict[str, Any]:
    return {
        "methods": [
            {
                "name": r.name,
                "feature_dim": r.feature_dim,
                "n_molecules": r.n_molecules,
                "reduction_method": r.reduction_method,
                "cluster_method": r.cluster_method,
                "artifact_prefix": r.artifact_prefix,
                "n_clusters": r.n_clusters,
                "n_noise": r.n_noise,
                "notes": r.notes,
            }
            for r in results
        ]
    }


def jaccard_overlap(left: Sequence[int], right: Sequence[int]) -> float:
    set_left = set(int(value) for value in left)
    set_right = set(int(value) for value in right)
    denom = max(1, len(set_left.union(set_right)))
    return len(set_left.intersection(set_right)) / denom


def compute_neighbor_overlap(
    neighbors_a: List[List[int]],
    neighbors_b: List[List[int]],
) -> Dict[str, Any]:
    overlaps = np.asarray(
        [jaccard_overlap(left, right) for left, right in zip(neighbors_a, neighbors_b)],
        dtype=np.float32,
    )
    return {
        "mean_jaccard_overlap": float(overlaps.mean()),
        "median_jaccard_overlap": float(np.median(overlaps)),
        "min_jaccard_overlap": float(overlaps.min()),
        "max_jaccard_overlap": float(overlaps.max()),
    }


def compute_cluster_agreement(
    labels_a: np.ndarray,
    labels_b: np.ndarray,
) -> Dict[str, Any]:
    try:
        from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score

        return {
            "adjusted_rand_score": float(adjusted_rand_score(labels_a, labels_b)),
            "normalized_mutual_info": float(
                normalized_mutual_info_score(labels_a, labels_b)
            ),
        }
    except Exception as exc:
        return {"error": f"cluster agreement metrics unavailable: {exc}"}


def build_cross_space_summary(
    artifacts: Dict[str, SpaceMethodArtifacts],
) -> Tuple[Dict[str, Any], pd.DataFrame]:
    available = sorted(artifacts.keys())
    comparisons: List[Dict[str, Any]] = []
    rows: List[Dict[str, Any]] = []
    for i, left_name in enumerate(available):
        for right_name in available[i + 1 :]:
            left = artifacts[left_name]
            right = artifacts[right_name]
            neighbor_overlap = compute_neighbor_overlap(left.neighbor_indices, right.neighbor_indices)
            cluster_agreement = compute_cluster_agreement(left.cluster_labels, right.cluster_labels)
            comparisons.append(
                {
                    "left_method": left_name,
                    "right_method": right_name,
                    "neighbor_overlap": neighbor_overlap,
                    "cluster_agreement": cluster_agreement,
                }
            )
            rows.append(
                {
                    "left_method": left_name,
                    "right_method": right_name,
                    "mean_jaccard_overlap": neighbor_overlap["mean_jaccard_overlap"],
                    "median_jaccard_overlap": neighbor_overlap["median_jaccard_overlap"],
                    "adjusted_rand_score": cluster_agreement.get("adjusted_rand_score"),
                    "normalized_mutual_info": cluster_agreement.get("normalized_mutual_info"),
                }
            )
    return {"comparisons": comparisons}, pd.DataFrame(rows)


def build_per_molecule_overlap_table(
    df: pd.DataFrame,
    artifacts: Dict[str, SpaceMethodArtifacts],
) -> pd.DataFrame:
    available = sorted(artifacts.keys())
    rows: List[Dict[str, Any]] = []
    for i, left_name in enumerate(available):
        for right_name in available[i + 1 :]:
            left = artifacts[left_name]
            right = artifacts[right_name]
            for idx, analysis_id in enumerate(df["analysis_id"].tolist()):
                rows.append(
                    {
                        "analysis_id": analysis_id,
                        "left_method": left_name,
                        "right_method": right_name,
                        "neighbor_jaccard_overlap": jaccard_overlap(
                            left.neighbor_indices[idx],
                            right.neighbor_indices[idx],
                        ),
                        "left_cluster_label": int(left.cluster_labels[idx]),
                        "right_cluster_label": int(right.cluster_labels[idx]),
                    }
                )
    return pd.DataFrame(rows)
def build_expansion_region_suggestions(
    df: pd.DataFrame,
    artifacts: Dict[str, SpaceMethodArtifacts],
    overlap_table: pd.DataFrame,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    out_df = df[["analysis_id", "name", "smiles_canonical", "electrolyte_family", "roles", "doi_count"]].copy()
    density_columns: List[str] = []
    for method_name, artifact in artifacts.items():
        column = f"{method_name}_density"
        out_df[column] = artifact.local_density_scores
        density_columns.append(column)
        out_df[f"{method_name}_cluster_label"] = artifact.cluster_labels

    if density_columns:
        density_percentiles = np.vstack(
            [normalize_to_percentile(out_df[column].to_numpy(dtype=np.float32)) for column in density_columns]
        )
        out_df["mean_density_percentile"] = density_percentiles.mean(axis=0)
    else:
        out_df["mean_density_percentile"] = 0.0

    if overlap_table.empty:
        out_df["mean_neighbor_overlap"] = 1.0
    else:
        overlap_mean = overlap_table.groupby("analysis_id")["neighbor_jaccard_overlap"].mean()
        out_df["mean_neighbor_overlap"] = out_df["analysis_id"].map(overlap_mean).fillna(1.0)

    cluster_label_columns = [column for column in out_df.columns if column.endswith("_cluster_label")]
    if cluster_label_columns:
        cluster_labels_frame = out_df[cluster_label_columns].to_numpy(dtype=np.int32)
        out_df["noise_method_count"] = (cluster_labels_frame == -1).sum(axis=1)
    else:
        out_df["noise_method_count"] = 0

    region_labels: List[str] = []
    reasons: List[str] = []
    method_count = max(1, len(artifacts))
    for _, row in out_df.iterrows():
        density = float(row["mean_density_percentile"])
        overlap = float(row["mean_neighbor_overlap"])
        noise_count = int(row["noise_method_count"])

        if density >= 0.72 and overlap >= 0.22 and noise_count == 0:
            region_labels.append("conservative")
            reasons.append("high local density and stable neighbors across spaces")
        elif density <= 0.30 or noise_count >= max(1, method_count // 2):
            region_labels.append("exploratory")
            reasons.append("low local density or repeated outlier behavior across spaces")
        elif overlap <= 0.14 and density >= 0.30:
            region_labels.append("bridge")
            reasons.append("moderate density but low cross-space neighbor agreement")
        elif density >= 0.55:
            region_labels.append("conservative")
            reasons.append("moderately dense region with acceptable neighborhood stability")
        else:
            region_labels.append("bridge")
            reasons.append("intermediate density with representation-dependent neighborhood structure")

    out_df["suggested_region"] = region_labels
    out_df["suggestion_reason"] = reasons
    summary = (
        out_df["suggested_region"]
        .value_counts()
        .rename_axis("region")
        .reset_index(name="count")
        .to_dict(orient="records")
    )
    return out_df, {"region_counts": summary}


def build_analysis_report(
    dataset_summary: Dict[str, Any],
    method_summary: Dict[str, Any],
    cross_space_summary: Dict[str, Any],
    region_summary: Dict[str, Any],
) -> str:
    lines = ["# Molecular Space Analysis Report", ""]
    lines.append("## Dataset")
    lines.append(f"- Input records: {dataset_summary['n_input_records']}")
    lines.append(f"- Analysis records: {dataset_summary['n_analysis_records']}")
    lines.append(f"- Skipped: {json.dumps(dataset_summary['skipped'], ensure_ascii=False)}")
    lines.append("")
    lines.append("## Method Summary")
    for method in method_summary["methods"]:
        lines.append(
            "- {name}: dim={feature_dim}, projection={reduction_method}, "
            "cluster={cluster_method}, clusters={n_clusters}, noise={n_noise}, notes={notes}".format(
                **method
            )
        )
    lines.append("")
    lines.append("## Cross-Space Comparison")
    if cross_space_summary["comparisons"]:
        for comparison in cross_space_summary["comparisons"]:
            lines.append(
                "- {left_method} vs {right_method}: mean overlap={mean:.3f}, "
                "ARI={ari}".format(
                    left_method=comparison["left_method"],
                    right_method=comparison["right_method"],
                    mean=comparison["neighbor_overlap"]["mean_jaccard_overlap"],
                    ari=comparison["cluster_agreement"].get("adjusted_rand_score", "n/a"),
                )
            )
    else:
        lines.append("- Only one method was available, so no cross-space comparison was generated.")
    lines.append("")
    lines.append("## Expansion Regions")
    for item in region_summary.get("region_counts", []):
        lines.append(f"- {item['region']}: {item['count']}")
    lines.append("")
    return "\n".join(lines)


def run_analysis(args: argparse.Namespace) -> Dict[str, Any]:
    seed_path = Path(args.seed_jsonl).resolve()
    output_dir = Path(args.output_dir).resolve()
    ensure_dir(output_dir)

    raw_records = load_jsonl_records(seed_path)
    df, summary = prepare_analysis_dataframe(
        raw_records=raw_records,
        keep_nonneutral=args.keep_nonneutral,
        keep_multifragment=args.keep_multifragment,
    )

    if df.empty:
        raise RuntimeError("No molecules remained after preprocessing.")

    save_dataframe(df, output_dir / "analysis_dataset.csv")
    role_counts = flatten_role_counts(df["roles"])
    family_counts = df["electrolyte_family"].value_counts().to_dict()

    global_summary: Dict[str, Any] = {
        **summary,
        "role_counts": role_counts,
        "family_counts": {str(k): int(v) for k, v in family_counts.items()},
        "mw_stats": {
            "min": float(df["mw"].min()),
            "median": float(df["mw"].median()),
            "max": float(df["mw"].max()),
        },
    }
    write_json(global_summary, output_dir / "dataset_summary.json")

    smiles_list = df["smiles_canonical"].tolist()
    results: List[SpaceMethodResult] = []
    available_artifacts: Dict[str, SpaceMethodArtifacts] = {}

    if "ecfp" in args.methods:
        logger.info("Running ECFP/Morgan space analysis on %d molecules.", len(smiles_list))
        ecfp_features = compute_ecfp_features(smiles_list)
        ecfp_similarity = compute_tanimoto_similarity(ecfp_features)
        ecfp_artifacts = save_method_outputs(
            df=df,
            features=ecfp_features,
            similarity=ecfp_similarity,
            method_name="ecfp",
            analysis_metric="jaccard",
            output_dir=output_dir,
            use_tsne=args.tsne,
            use_umap=args.use_umap,
            use_hdbscan=args.use_hdbscan,
            cluster_k=args.cluster_k,
            neighbors_k=args.neighbors_k,
            representatives_per_cluster=args.representatives_per_cluster,
            max_hdbscan_clusters=args.max_hdbscan_clusters,
        )
        results.append(ecfp_artifacts.result)
        available_artifacts["ecfp"] = ecfp_artifacts

    if "smiles_lm" in args.methods:
        logger.info("Running SMILES language-model space analysis.")
        try:
            smiles_features, note = compute_smiles_lm_features(
                smiles_list=smiles_list,
                model_name=args.smiles_model,
                embedding_file=args.smiles_embedding_file,
                device=args.device,
                batch_size=args.batch_size,
                offline_models=args.offline_models,
                pooling=args.smiles_pooling,
            )
            smiles_similarity = cosine_similarity(smiles_features).astype(np.float32)
            smiles_artifacts = save_method_outputs(
                df=df,
                features=smiles_features,
                similarity=smiles_similarity,
                method_name="smiles_lm",
                analysis_metric="cosine",
                output_dir=output_dir,
                use_tsne=args.tsne,
                use_umap=args.use_umap,
                use_hdbscan=args.use_hdbscan,
                cluster_k=args.cluster_k,
                neighbors_k=args.neighbors_k,
                representatives_per_cluster=args.representatives_per_cluster,
                max_hdbscan_clusters=args.max_hdbscan_clusters,
                notes=note,
            )
            results.append(smiles_artifacts.result)
            available_artifacts["smiles_lm"] = smiles_artifacts
        except Exception as exc:
            note = (
                "SMILES LM analysis was skipped because no usable embedding backend was "
                f"available: {exc}"
            )
            logger.warning(note)
            results.append(
                SpaceMethodResult(
                    name="smiles_lm",
                    feature_dim=0,
                    n_molecules=len(smiles_list),
                    reduction_method="not_run",
                    cluster_method="not_run",
                    artifact_prefix="smiles_lm/smiles_lm",
                    n_clusters=0,
                    n_noise=0,
                    notes=note,
                )
            )

    if "smiles_transformer" in args.methods:
        logger.info("Running SMILES Transformer space analysis.")
        try:
            smiles_transformer_features, note = compute_smiles_transformer_features(
                smiles_list=smiles_list,
                model_dir=args.smiles_transformer_model_dir,
                device=args.device,
                batch_size=args.batch_size,
            )
            smiles_transformer_similarity = cosine_similarity(smiles_transformer_features).astype(np.float32)
            smiles_transformer_artifacts = save_method_outputs(
                df=df,
                features=smiles_transformer_features,
                similarity=smiles_transformer_similarity,
                method_name="smiles_transformer",
                analysis_metric="cosine",
                output_dir=output_dir,
                use_tsne=args.tsne,
                use_umap=args.use_umap,
                use_hdbscan=args.use_hdbscan,
                cluster_k=args.cluster_k,
                neighbors_k=args.neighbors_k,
                representatives_per_cluster=args.representatives_per_cluster,
                max_hdbscan_clusters=args.max_hdbscan_clusters,
                notes=note,
            )
            results.append(smiles_transformer_artifacts.result)
            available_artifacts["smiles_transformer"] = smiles_transformer_artifacts
        except Exception as exc:
            note = (
                "SMILES Transformer analysis was skipped because no usable backend was "
                f"available: {exc}"
            )
            logger.warning(note)
            results.append(
                SpaceMethodResult(
                    name="smiles_transformer",
                    feature_dim=0,
                    n_molecules=len(smiles_list),
                    reduction_method="not_run",
                    cluster_method="not_run",
                    artifact_prefix="smiles_transformer/smiles_transformer",
                    n_clusters=0,
                    n_noise=0,
                    notes=note,
                )
            )

    if "gnn" in args.methods:
        logger.info("Running graph embedding space analysis.")
        try:
            gnn_features, note = compute_gnn_features(
                smiles_list=smiles_list,
                embedding_file=args.gnn_embedding_file,
                graph_model=args.graph_model,
                device=args.device,
                mhg_model_dir=args.mhg_model_dir,
                mhg_source_dir=args.mhg_source_dir,
                grover_cache_dir=args.grover_cache_dir,
                grover_source_dir=args.grover_source_dir,
            )
            gnn_similarity = cosine_similarity(gnn_features).astype(np.float32)
            gnn_artifacts = save_method_outputs(
                df=df,
                features=gnn_features,
                similarity=gnn_similarity,
                method_name="gnn",
                analysis_metric="cosine",
                output_dir=output_dir,
                use_tsne=args.tsne,
                use_umap=args.use_umap,
                use_hdbscan=args.use_hdbscan,
                cluster_k=args.cluster_k,
                neighbors_k=args.neighbors_k,
                representatives_per_cluster=args.representatives_per_cluster,
                max_hdbscan_clusters=args.max_hdbscan_clusters,
                notes=note,
            )
            results.append(gnn_artifacts.result)
            available_artifacts["gnn"] = gnn_artifacts
        except Exception as exc:
            note = (
                "GNN analysis was skipped because no usable graph embedding backend was "
                f"available: {exc}"
            )
            logger.warning(note)
            results.append(
                SpaceMethodResult(
                    name="gnn",
                    feature_dim=0,
                    n_molecules=len(smiles_list),
                    reduction_method="not_run",
                    cluster_method="not_run",
                    artifact_prefix="gnn/gnn",
                    n_clusters=0,
                    n_noise=0,
                    notes=note,
                )
            )
    method_summary = build_method_summary(results)
    write_json(method_summary, output_dir / "method_summary.json")
    cross_space_summary, cross_space_df = build_cross_space_summary(available_artifacts)
    write_json(cross_space_summary, output_dir / "cross_space_summary.json")
    if not cross_space_df.empty:
        save_dataframe(cross_space_df, output_dir / "cross_space_summary.csv")

    overlap_table = build_per_molecule_overlap_table(df=df, artifacts=available_artifacts)
    if not overlap_table.empty:
        save_dataframe(overlap_table, output_dir / "cross_space_neighbor_overlap_by_molecule.csv")

    region_df, region_summary = build_expansion_region_suggestions(
        df=df,
        artifacts=available_artifacts,
        overlap_table=overlap_table,
    )
    save_dataframe(region_df, output_dir / "expansion_region_suggestions.csv")
    write_json(region_summary, output_dir / "expansion_region_summary.json")

    report = build_analysis_report(
        dataset_summary=global_summary,
        method_summary=method_summary,
        cross_space_summary=cross_space_summary,
        region_summary=region_summary,
    )
    write_markdown(report, output_dir / "analysis_report.md")
    return {
        "dataset": global_summary,
        **method_summary,
        "cross_space": cross_space_summary,
        "region_summary": region_summary,
    }


def main(argv: List[str] | None = None) -> None:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    configure_logging(args.log_level)
    summary = run_analysis(args)
    logger.info(
        "Space analysis completed for methods: %s",
        ", ".join(method["name"] for method in summary["methods"]),
    )
