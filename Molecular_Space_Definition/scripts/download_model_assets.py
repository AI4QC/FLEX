from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, List

import gdown
from huggingface_hub import hf_hub_download, snapshot_download


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROJECT_DIR = PROJECT_ROOT / "Molecular_Space_Definition"
MODEL_DIR = PROJECT_DIR / "models"
THIRD_PARTY_DIR = PROJECT_DIR / "third_party"
DEFAULT_ENDPOINT = "https://huggingface.co"


ASSET_SPECS: Dict[str, Dict[str, object]] = {
    "chemberta": {
        "kind": "snapshot",
        "repo_id": "DeepChem/ChemBERTa-77M-MTR",
        "repo_type": "model",
        "local_dir": MODEL_DIR / "chemberta" / "DeepChem_ChemBERTa-77M-MTR",
        "allow_patterns": [
            "config.json",
            "pytorch_model.bin",
            "tokenizer.json",
            "tokenizer_config.json",
            "vocab.json",
            "merges.txt",
            "special_tokens_map.json",
            "added_tokens.json",
            "training_args.bin",
        ],
        "required_files": ["config.json", "pytorch_model.bin", "tokenizer.json"],
    },
    "smiles_transformer": {
        "kind": "snapshot",
        "repo_id": "ml6team/ML6-UniKP",
        "repo_type": "space",
        "local_dir": MODEL_DIR / "smiles_transformer",
        "allow_patterns": [
            "trfm_12_23000.pkl",
            "vocab.pkl",
            "vocab_content.txt",
            "build_vocab.py",
            "pretrain_trfm.py",
            "utils.py",
        ],
        "required_files": ["trfm_12_23000.pkl", "vocab.pkl", "build_vocab.py", "pretrain_trfm.py"],
    },
    "mhg_ged_weights": {
        "kind": "files",
        "repo_id": "ibm/materials.mhg-ged",
        "repo_type": "model",
        "local_dir": MODEL_DIR / "mhg_ged",
        "files": ["pytorch_model.bin"],
        "required_files": ["pytorch_model.bin"],
    },
    "mhg_ged_source": {
        "kind": "snapshot",
        "repo_id": "ibm-research/FM4M-demo1",
        "repo_type": "space",
        "local_dir": THIRD_PARTY_DIR / "mhg_space",
        "allow_patterns": ["models/mhg_model/**"],
        "ignore_patterns": ["*.DS_Store", "**/__pycache__/**"],
        "required_files": ["models/mhg_model/load.py", "models/mhg_model/models/mhgvae.py"],
    },
    "grover_base": {
        "kind": "gdown",
        "local_dir": MODEL_DIR / "grover" / "huggingmolecules_cache",
        "downloads": {
            "grover_base.json": "https://drive.google.com/uc?id=1IJUedzhWSiPDdiVPKyAhv0JAsH_xqKHz",
            "grover_base.pt": "https://drive.google.com/uc?id=1FbBQFRbEIItfCjumjvY_zepGq56dSClU",
        },
        "required_files": ["grover_base.json", "grover_base.pt"],
    },
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download project-local model assets for molecular space analysis.")
    parser.add_argument(
        "--assets",
        nargs="+",
        default=["all"],
        choices=["all", *sorted(ASSET_SPECS.keys())],
        help="Assets to download.",
    )
    parser.add_argument(
        "--endpoint",
        type=str,
        default=DEFAULT_ENDPOINT,
        help="Hugging Face endpoint or mirror used for downloads.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force re-download even if the required local files already exist.",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=4,
        help="Parallel workers for snapshot downloads.",
    )
    return parser.parse_args()


def required_files_exist(spec: Dict[str, object]) -> bool:
    local_dir = Path(spec["local_dir"])
    required_files: List[str] = spec["required_files"]  # type: ignore[assignment]
    return all((local_dir / relative_path).exists() for relative_path in required_files)


def download_snapshot(spec: Dict[str, object], endpoint: str, force: bool, max_workers: int) -> Path:
    local_dir = Path(spec["local_dir"])
    local_dir.mkdir(parents=True, exist_ok=True)
    snapshot_download(
        repo_id=str(spec["repo_id"]),
        repo_type=str(spec["repo_type"]),
        local_dir=str(local_dir),
        endpoint=endpoint,
        allow_patterns=spec.get("allow_patterns"),
        ignore_patterns=spec.get("ignore_patterns"),
        force_download=force,
        max_workers=max_workers,
    )
    return local_dir


def download_files(spec: Dict[str, object], endpoint: str, force: bool) -> Path:
    local_dir = Path(spec["local_dir"])
    local_dir.mkdir(parents=True, exist_ok=True)
    for filename in spec["files"]:  # type: ignore[index]
        target_path = local_dir / str(filename)
        if target_path.exists() and not force:
            continue
        hf_hub_download(
            repo_id=str(spec["repo_id"]),
            repo_type=str(spec["repo_type"]),
            filename=str(filename),
            local_dir=str(local_dir),
            endpoint=endpoint,
            force_download=force,
        )
    return local_dir


def download_gdown_assets(spec: Dict[str, object], force: bool) -> Path:
    local_dir = Path(spec["local_dir"])
    local_dir.mkdir(parents=True, exist_ok=True)
    downloads: Dict[str, str] = spec["downloads"]  # type: ignore[assignment]
    for filename, url in downloads.items():
        target_path = local_dir / filename
        if target_path.exists() and not force:
            continue
        try:
            gdown.download(url, str(target_path), quiet=False, fuzzy=True)
        except TypeError:
            # gdown >= 6 removed the fuzzy argument; the Google Drive URL is
            # already normalized enough for direct download.
            gdown.download(url, str(target_path), quiet=False)
    return local_dir


def main() -> None:
    args = parse_args()
    requested_assets = sorted(ASSET_SPECS) if "all" in args.assets else args.assets

    for asset_name in requested_assets:
        spec = ASSET_SPECS[asset_name]
        local_dir = Path(spec["local_dir"])

        if required_files_exist(spec) and not args.force:
            print(f"[skip] {asset_name}: already present in {local_dir}")
            continue

        print(f"[download] {asset_name} -> {local_dir}")
        if spec["kind"] == "snapshot":
            resolved_dir = download_snapshot(
                spec=spec,
                endpoint=args.endpoint,
                force=args.force,
                max_workers=args.max_workers,
            )
        elif spec["kind"] == "gdown":
            resolved_dir = download_gdown_assets(spec=spec, force=args.force)
        else:
            resolved_dir = download_files(
                spec=spec,
                endpoint=args.endpoint,
                force=args.force,
            )
        print(f"[done] {asset_name}: {resolved_dir}")


if __name__ == "__main__":
    main()
