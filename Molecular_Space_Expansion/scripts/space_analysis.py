from __future__ import annotations

import argparse
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

import numpy as np
import pandas as pd
from rdkit import Chem, DataStructs
from rdkit.Chem import Descriptors, rdFingerprintGenerator
from sklearn.cluster import AgglomerativeClustering
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE
from sklearn.metrics.pairwise import cosine_similarity

from .phase1_rdkit_utils import (
    canonicalize_smiles,
    classify_electrolyte_family,
    count_fragments,
    total_formal_charge,
)


logger = logging.getLogger(__name__)


DEFAULT_SEED_JSONL = (
    Path(__file__).resolve().parents[2]
    / "LLM_RAG_V3"
    / "results"
    / "clean_data_result"
    / "fluorinated_electrolytes_clean.jsonl"
)
DEFAULT_OUTPUT_DIR = (
    Path(__file__).resolve().parents[2]
    / "Molecular_Space_Expansion"
    / "space_analysis_outputs"
)

DEFAULT_SMILES_MODEL = "DeepChem/ChemBERTa-77M-MTR"
DEFAULT_GRAPH_MODEL = "none"
MORGAN_GENERATOR = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)


@dataclass
class SpaceMethodResult:
    name: str
    feature_dim: int
    n_molecules: int
    reduction_method: str
    cluster_method: str
    artifact_prefix: str
    notes: str = ""


@dataclass
class SpaceMethodArtifacts:
    result: SpaceMethodResult
    cluster_labels: np.ndarray
    neighbor_indices: List[List[int]]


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
        choices=["ecfp", "smiles_lm", "gnn"],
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
        help=(
            "Placeholder model id for future GNN support. The current implementation "
            "requires a precomputed embedding file."
        ),
    )
    parser.add_argument(
        "--smiles-embedding-file",
        type=str,
        default=None,
        help="Optional .npy file with precomputed SMILES LM embeddings.",
    )
    parser.add_argument(
        "--gnn-embedding-file",
        type=str,
        default=None,
        help="Optional .npy file with precomputed GNN embeddings.",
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
    parser.add_argument("--log-level", type=str, default="INFO")
    return parser


def configure_logging(level: str) -> None:
    numeric = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def load_jsonl_records(path: Path) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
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
    raw_records: Iterable[Dict[str, Any]],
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
        "n_input_records": len(list(raw_records)) if not isinstance(raw_records, list) else len(raw_records),
        "n_analysis_records": int(len(df)),
        "skipped": skipped,
    }
    return df, summary


def save_dataframe(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")


def write_json(data: Dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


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


def try_reduce_to_2d(features: np.ndarray, use_tsne: bool, use_umap: bool) -> Tuple[np.ndarray, str]:
    if use_umap and not use_tsne:
        try:
            import umap

            coords = umap.UMAP(
                n_components=2,
                n_neighbors=min(15, max(5, features.shape[0] // 25)),
                min_dist=0.1,
                metric="euclidean",
                random_state=42,
            ).fit_transform(features)
            return coords.astype(np.float32), "umap"
        except Exception:
            pass

    if not use_tsne:
        coords = PCA(n_components=2, random_state=42).fit_transform(features)
        return coords, "pca"

    perplexity = max(5, min(30, features.shape[0] // 8))
    coords = TSNE(
        n_components=2,
        init="pca",
        learning_rate="auto",
        random_state=42,
        perplexity=perplexity,
    ).fit_transform(features)
    return coords, "tsne"


def cluster_features(features: np.ndarray, n_clusters: int) -> Tuple[np.ndarray, str]:
    if len(features) < 3:
        return np.zeros((len(features),), dtype=int), "single_cluster"
    model = AgglomerativeClustering(n_clusters=min(n_clusters, len(features)))
    labels = model.fit_predict(features)
    return labels.astype(int), "agglomerative"


def cluster_features_hdbscan(features: np.ndarray, n_clusters: int, use_hdbscan: bool) -> Tuple[np.ndarray, str]:
    if len(features) < 3:
        return np.zeros((len(features),), dtype=int), "single_cluster"
    try:
        if use_hdbscan:
            import hdbscan

            labels = hdbscan.HDBSCAN(
                min_cluster_size=max(5, min(20, len(features) // 20)),
                metric="euclidean",
            ).fit_predict(features)
            return labels.astype(int), "hdbscan"
    except Exception:
        logger.warning("HDBSCAN is unavailable; falling back to agglomerative clustering.")
    return cluster_features(features, n_clusters=n_clusters)


def top_neighbors_from_similarity(similarity: np.ndarray, top_k: int = 5) -> List[List[int]]:
    neighbors: List[List[int]] = []
    for i in range(similarity.shape[0]):
        order = np.argsort(-similarity[i])
        order = [int(j) for j in order if int(j) != i][:top_k]
        neighbors.append(order)
    return neighbors


def save_method_outputs(
    df: pd.DataFrame,
    features: np.ndarray,
    similarity: np.ndarray,
    method_name: str,
    output_dir: Path,
    use_tsne: bool,
    use_umap: bool,
    use_hdbscan: bool,
    cluster_k: int,
) -> SpaceMethodArtifacts:
    method_dir = output_dir / method_name
    ensure_dir(method_dir)

    coords, reduction_method = try_reduce_to_2d(features, use_tsne=use_tsne, use_umap=use_umap)
    cluster_labels, cluster_method = cluster_features_hdbscan(
        features,
        n_clusters=cluster_k,
        use_hdbscan=use_hdbscan,
    )
    neighbor_indices = top_neighbors_from_similarity(similarity, top_k=5)

    out_df = df.copy()
    out_df["x"] = coords[:, 0]
    out_df["y"] = coords[:, 1]
    out_df["cluster_label"] = cluster_labels
    out_df["top5_neighbor_ids"] = [
        ";".join(df.iloc[idxs]["analysis_id"].tolist()) for idxs in neighbor_indices
    ]

    save_dataframe(out_df, method_dir / f"{method_name}_projection.csv")
    np.save(method_dir / f"{method_name}_features.npy", features)
    np.save(method_dir / f"{method_name}_similarity.npy", similarity)

    result = SpaceMethodResult(
        name=method_name,
        feature_dim=int(features.shape[1]),
        n_molecules=int(features.shape[0]),
        reduction_method=reduction_method,
        cluster_method=cluster_method,
        artifact_prefix=str(method_dir / method_name),
    )
    return SpaceMethodArtifacts(
        result=result,
        cluster_labels=cluster_labels,
        neighbor_indices=neighbor_indices,
    )


def compute_smiles_lm_features(
    smiles_list: List[str],
    model_name: str,
    embedding_file: str | None,
) -> np.ndarray:
    if embedding_file:
        arr = np.load(embedding_file)
        if arr.shape[0] != len(smiles_list):
            raise ValueError("Precomputed SMILES embedding count does not match molecule count.")
        return arr.astype(np.float32)

    try:
        import torch
        from transformers import AutoModel, AutoTokenizer
    except Exception as exc:
        raise RuntimeError(
            "transformers is not installed. Provide --smiles-embedding-file or install transformers."
        ) from exc

    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=True)
    model = AutoModel.from_pretrained(model_name, local_files_only=True)
    model.eval()

    outputs: List[np.ndarray] = []
    batch_size = 32
    with torch.no_grad():
        for start in range(0, len(smiles_list), batch_size):
            batch = smiles_list[start : start + batch_size]
            if start == 0 or start % (batch_size * 5) == 0:
                logger.info(
                    "SMILES LM embedding progress: %d/%d molecules processed.",
                    start,
                    len(smiles_list),
                )
            encoded = tokenizer(
                batch,
                return_tensors="pt",
                truncation=True,
                padding=True,
                max_length=128,
            )
            hidden = model(**encoded).last_hidden_state
            mask = encoded["attention_mask"].unsqueeze(-1)
            pooled = (hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1)
            outputs.extend(pooled.cpu().numpy().astype(np.float32))
    return np.vstack(outputs)


def compute_gnn_features(
    smiles_list: List[str],
    embedding_file: str | None,
) -> np.ndarray:
    if embedding_file:
        arr = np.load(embedding_file)
        if arr.shape[0] != len(smiles_list):
            raise ValueError("Precomputed GNN embedding count does not match molecule count.")
        return arr.astype(np.float32)
    raise RuntimeError(
        "No local pretrained GNN backend is available yet. Provide --gnn-embedding-file "
        "to analyze a precomputed graph embedding space."
    )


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
                "notes": r.notes,
            }
            for r in results
        ]
    }


def compute_neighbor_overlap(
    neighbors_a: List[List[int]],
    neighbors_b: List[List[int]],
) -> Dict[str, Any]:
    overlaps: List[float] = []
    for left, right in zip(neighbors_a, neighbors_b):
        set_left = set(left)
        set_right = set(right)
        denom = max(1, len(set_left.union(set_right)))
        overlaps.append(len(set_left.intersection(set_right)) / denom)
    arr = np.asarray(overlaps, dtype=np.float32)
    return {
        "mean_jaccard_overlap": float(arr.mean()),
        "median_jaccard_overlap": float(np.median(arr)),
        "min_jaccard_overlap": float(arr.min()),
        "max_jaccard_overlap": float(arr.max()),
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
) -> Dict[str, Any]:
    available = sorted(artifacts.keys())
    comparisons: List[Dict[str, Any]] = []
    for i, left_name in enumerate(available):
        for right_name in available[i + 1 :]:
            left = artifacts[left_name]
            right = artifacts[right_name]
            comparisons.append(
                {
                    "left_method": left_name,
                    "right_method": right_name,
                    "neighbor_overlap": compute_neighbor_overlap(
                        left.neighbor_indices,
                        right.neighbor_indices,
                    ),
                    "cluster_agreement": compute_cluster_agreement(
                        left.cluster_labels,
                        right.cluster_labels,
                    ),
                }
            )
    return {"comparisons": comparisons}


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
    role_counts = (
        df["roles"]
        .str.split(";")
        .explode()
        .replace("", np.nan)
        .dropna()
        .value_counts()
        .to_dict()
    )
    family_counts = df["electrolyte_family"].value_counts().to_dict()

    global_summary: Dict[str, Any] = {
        **summary,
        "role_counts": role_counts,
        "family_counts": family_counts,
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
            output_dir=output_dir,
            use_tsne=args.tsne,
            use_umap=args.use_umap,
            use_hdbscan=args.use_hdbscan,
            cluster_k=args.cluster_k,
        )
        results.append(ecfp_artifacts.result)
        available_artifacts["ecfp"] = ecfp_artifacts

    if "smiles_lm" in args.methods:
        logger.info("Running SMILES language-model space analysis.")
        try:
            smiles_features = compute_smiles_lm_features(
                smiles_list=smiles_list,
                model_name=args.smiles_model,
                embedding_file=args.smiles_embedding_file,
            )
            smiles_similarity = cosine_similarity(smiles_features)
            smiles_artifacts = save_method_outputs(
                df=df,
                features=smiles_features,
                similarity=smiles_similarity.astype(np.float32),
                method_name="smiles_lm",
                output_dir=output_dir,
                use_tsne=args.tsne,
                use_umap=args.use_umap,
                use_hdbscan=args.use_hdbscan,
                cluster_k=args.cluster_k,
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
                    artifact_prefix=str(output_dir / "smiles_lm" / "smiles_lm"),
                    notes=note,
                )
            )

    if "gnn" in args.methods:
        logger.info("Running graph embedding space analysis.")
        try:
            gnn_features = compute_gnn_features(
                smiles_list=smiles_list,
                embedding_file=args.gnn_embedding_file,
            )
            gnn_similarity = cosine_similarity(gnn_features)
            gnn_artifacts = save_method_outputs(
                df=df,
                features=gnn_features,
                similarity=gnn_similarity.astype(np.float32),
                method_name="gnn",
                output_dir=output_dir,
                use_tsne=args.tsne,
                use_umap=args.use_umap,
                use_hdbscan=args.use_hdbscan,
                cluster_k=args.cluster_k,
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
                    artifact_prefix=str(output_dir / "gnn" / "gnn"),
                    notes=note,
                )
            )

    method_summary = build_method_summary(results)
    write_json(method_summary, output_dir / "method_summary.json")
    cross_space_summary = build_cross_space_summary(available_artifacts)
    write_json(cross_space_summary, output_dir / "cross_space_summary.json")
    return {"dataset": global_summary, **method_summary}


def main(argv: List[str] | None = None) -> None:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    configure_logging(args.log_level)
    summary = run_analysis(args)
    logger.info("Space analysis completed for methods: %s", ", ".join(m["name"] for m in summary["methods"]))
