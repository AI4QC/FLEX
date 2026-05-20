from __future__ import annotations

import logging
from typing import Dict, List

import numpy as np
import pandas as pd
from rdkit import Chem, DataStructs
from rdkit.Chem import rdFingerprintGenerator
from sklearn.metrics.pairwise import cosine_similarity

from Molecular_Space_Definition.scripts.analysis.space_analysis import (
    DEFAULT_SMILES_TRANSFORMER_DIR,
    compute_smiles_transformer_features,
)

from .config import GenerationConfig
from .io_utils import path_exists, read_csv, resolve_io_path, write_csv
from .space_data import resolve_smiles_space_file


MORGAN_GENERATOR = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)
MAPPER_MODE = "smiles_transformer_real_v1"
logger = logging.getLogger(__name__)


def _ecfp_feature(smiles: str) -> np.ndarray:
    mol = Chem.MolFromSmiles(smiles)
    fp = MORGAN_GENERATOR.GetFingerprint(mol)
    arr = np.zeros((2048,), dtype=np.float32)
    DataStructs.ConvertToNumpyArray(fp, arr)
    return arr


def _normalize_rows(values: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(values, axis=1, keepdims=True)
    norms = np.where(norms > 0, norms, 1.0)
    return values / norms


def _compute_candidate_smiles_transformer_features(
    smiles_list: List[str],
    *,
    device: str = "auto",
    batch_size: int = 0,
) -> np.ndarray:
    try:
        logger.info("Computing SMILES Transformer features for %d candidate molecules.", len(smiles_list))
        features, _ = compute_smiles_transformer_features(
            smiles_list=smiles_list,
            model_dir=str(DEFAULT_SMILES_TRANSFORMER_DIR),
            device=device,
            batch_size=batch_size,
        )
        logger.info("Finished SMILES Transformer candidate feature computation.")
    except Exception as exc:
        raise RuntimeError(
            "SMILES Transformer candidate remapping requires local model assets. "
            "Run `python Molecular_Space_Definition/scripts/analysis/download_model_assets.py --assets smiles_transformer` "
            "and ensure the helper files are present under `Molecular_Space_Definition/models/smiles_transformer/`."
        ) from exc
    return _normalize_rows(np.asarray(features, dtype=np.float32))


def _load_seed_assets(config: GenerationConfig) -> Dict[str, object]:
    data_dir = config.space_dir / "data"
    smiles_projection = read_csv(resolve_smiles_space_file(config, "smiles_transformer_projection.csv"))

    smiles_features = np.load(resolve_io_path(resolve_smiles_space_file(config, "smiles_transformer_features.npy")))
    smiles_features = _normalize_rows(np.asarray(smiles_features, dtype=np.float32))

    ecfp_projection_path = data_dir / "ecfp" / "ecfp_projection.csv"
    ecfp_features_path = data_dir / "ecfp" / "ecfp_features.npy"
    has_ecfp = path_exists(ecfp_projection_path) and path_exists(ecfp_features_path)
    ecfp_ids: List[str] = []
    ecfp_features = np.zeros((0, 2048), dtype=np.float32)
    ecfp_cluster_map: Dict[str, object] = {}
    if has_ecfp:
        ecfp_projection = read_csv(ecfp_projection_path)
        ecfp_features = np.load(resolve_io_path(ecfp_features_path))
        ecfp_ids = ecfp_projection["analysis_id"].astype(str).tolist()
        if ecfp_features.shape[0] != len(ecfp_ids):
            raise ValueError("ECFP feature rows do not match ecfp_projection.csv analysis_id order.")
        ecfp_cluster_map = dict(zip(ecfp_projection["analysis_id"], ecfp_projection["cluster_label"]))

    smiles_ids = smiles_projection["analysis_id"].astype(str).tolist()
    if smiles_features.shape[0] != len(smiles_ids):
        raise ValueError("SMILES Transformer feature rows do not match smiles_transformer_projection.csv analysis_id order.")

    smiles_projection["cluster_label"] = pd.to_numeric(smiles_projection["cluster_label"], errors="coerce").fillna(-1).astype(int)
    non_noise = smiles_projection[smiles_projection["cluster_label"] != -1].copy()
    cluster_labels = sorted(non_noise["cluster_label"].unique().tolist())
    centroids = []
    for cluster_label in cluster_labels:
        idxs = non_noise.index[non_noise["cluster_label"] == cluster_label].tolist()
        centroid = smiles_features[idxs].mean(axis=0, keepdims=True)
        centroids.append(_normalize_rows(np.asarray(centroid, dtype=np.float32))[0])

    return {
        "ecfp_ids": ecfp_ids,
        "ecfp_features": np.asarray(ecfp_features, dtype=np.float32),
        "ecfp_cluster_map": ecfp_cluster_map,
        "has_ecfp": has_ecfp,
        "smiles_ids": smiles_ids,
        "smiles_features": smiles_features,
        "smiles_cluster_map": dict(zip(smiles_projection["analysis_id"], smiles_projection["cluster_label"])),
        "cluster_labels": cluster_labels,
        "cluster_centroids": np.asarray(centroids, dtype=np.float32),
        "non_noise_cluster_count": len(cluster_labels),
    }


def _rank_target_cluster(
    centroid_sims: np.ndarray,
    cluster_labels: List[int],
    target_cluster: int,
) -> tuple[float, float]:
    if target_cluster not in cluster_labels:
        return np.nan, np.nan
    target_pos = cluster_labels.index(int(target_cluster))
    order = np.argsort(-centroid_sims)
    rank = float(np.flatnonzero(order == target_pos)[0] + 1)
    similarity = float(centroid_sims[target_pos])
    return rank, similarity


def map_candidates_to_space(filtered_df: pd.DataFrame, config: GenerationConfig) -> pd.DataFrame:
    seed_assets = _load_seed_assets(config)
    work = filtered_df.copy()
    for column, default in [
        ("nearest_seed_ecfp", ""),
        ("nearest_seed_smiles_transformer", ""),
        ("nearest_seed_gnn", ""),
        ("ecfp_similarity", np.nan),
        ("smiles_transformer_similarity", np.nan),
        ("gnn_similarity", np.nan),
        ("ecfp_cluster", np.nan),
        ("smiles_transformer_cluster", np.nan),
        ("gnn_cluster", np.nan),
        ("target_cluster_centroid_similarity", np.nan),
        ("target_cluster_rank_in_smiles_space", np.nan),
        ("smiles_transformer_non_noise_cluster_count", float(seed_assets["non_noise_cluster_count"])),
        ("space_mapper_mode", MAPPER_MODE),
    ]:
        work[column] = default

    valid_mask = work["smiles_canonical"].fillna("").astype(str).str.len() > 0
    if not valid_mask.any():
        write_csv(work, config.output_dir / "mapped" / "candidates_mapped.csv")
        return work

    candidate_smiles = work.loc[valid_mask, "smiles_canonical"].astype(str).tolist()
    candidate_smiles_features = _compute_candidate_smiles_transformer_features(
        candidate_smiles,
        device=getattr(config, "smiles_transformer_device", "auto"),
        batch_size=getattr(config, "smiles_transformer_batch_size", 0),
    )
    if candidate_smiles_features.shape[1] != seed_assets["smiles_features"].shape[1]:
        raise ValueError(
            "Candidate SMILES Transformer embedding dimension does not match the published seed feature dimension."
        )

    has_ecfp = bool(seed_assets.get("has_ecfp", False))
    if has_ecfp:
        candidate_ecfp = np.vstack([_ecfp_feature(smiles) for smiles in candidate_smiles]).astype(np.float32)
        ecfp_sims = cosine_similarity(candidate_ecfp, seed_assets["ecfp_features"])
        ecfp_nn = np.argmax(ecfp_sims, axis=1)
    else:
        ecfp_sims = np.zeros((len(candidate_smiles), 1), dtype=np.float32)
        ecfp_nn = np.zeros((len(candidate_smiles),), dtype=int)
    smiles_sims = cosine_similarity(candidate_smiles_features, seed_assets["smiles_features"])
    centroid_sims = cosine_similarity(candidate_smiles_features, seed_assets["cluster_centroids"])

    smiles_nn = np.argmax(smiles_sims, axis=1)
    centroid_nn = np.argmax(centroid_sims, axis=1)

    valid_indices = work.index[valid_mask].tolist()
    cluster_labels: List[int] = seed_assets["cluster_labels"]  # type: ignore[assignment]
    for row_pos, df_index in enumerate(valid_indices):
        target_cluster = int(work.at[df_index, "target_cluster"])
        mapped_cluster = int(cluster_labels[int(centroid_nn[row_pos])])
        rank, target_centroid_similarity = _rank_target_cluster(
            centroid_sims=centroid_sims[row_pos],
            cluster_labels=cluster_labels,
            target_cluster=target_cluster,
        )
        ecfp_seed_id = str(seed_assets["ecfp_ids"][int(ecfp_nn[row_pos])]) if has_ecfp else ""
        smiles_seed_id = str(seed_assets["smiles_ids"][int(smiles_nn[row_pos])])

        work.at[df_index, "nearest_seed_ecfp"] = ecfp_seed_id
        work.at[df_index, "nearest_seed_smiles_transformer"] = smiles_seed_id
        work.at[df_index, "nearest_seed_gnn"] = ""
        work.at[df_index, "ecfp_similarity"] = float(ecfp_sims[row_pos, int(ecfp_nn[row_pos])]) if has_ecfp else 0.0
        work.at[df_index, "smiles_transformer_similarity"] = float(smiles_sims[row_pos, int(smiles_nn[row_pos])])
        work.at[df_index, "gnn_similarity"] = np.nan
        work.at[df_index, "ecfp_cluster"] = seed_assets["ecfp_cluster_map"].get(ecfp_seed_id) if has_ecfp else np.nan
        work.at[df_index, "smiles_transformer_cluster"] = mapped_cluster
        work.at[df_index, "gnn_cluster"] = np.nan
        work.at[df_index, "target_cluster_centroid_similarity"] = target_centroid_similarity
        work.at[df_index, "target_cluster_rank_in_smiles_space"] = rank
        work.at[df_index, "space_mapper_mode"] = MAPPER_MODE

    write_csv(work, config.output_dir / "mapped" / "candidates_mapped.csv")
    return work
