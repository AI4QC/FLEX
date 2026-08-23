"""Rebuild a payload manifest from existing request files without API calls."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def relative(path: Path, repo: Path) -> str:
    try:
        return path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def set_digest(rows: list[tuple[str, str]]) -> str:
    digest = hashlib.sha256()
    for name, file_hash in sorted(rows):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_hash.encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def build_manifest(repo: Path, output_dir: Path, registry_path: Path) -> dict[str, Any]:
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    registry_models = {row["tag"]: row for row in registry["models"]}
    model_dirs = sorted(path for path in output_dir.iterdir() if path.is_dir())
    if not model_dirs:
        raise ValueError(f"no model directories under {output_dir}")

    outputs: list[str] = []
    output_hash_rows: list[tuple[str, str]] = []
    per_model_counts: dict[str, int] = {}
    per_model_digests: dict[str, str] = {}
    model_records: list[dict[str, Any]] = []
    source_sets: list[set[Path]] = []
    filename_sets: list[set[str]] = []

    for model_dir in model_dirs:
        tag = model_dir.name
        if tag not in registry_models:
            raise ValueError(f"model directory is absent from registry: {tag}")
        files = sorted(model_dir.glob("*.request.json"))
        if not files:
            continue
        model_hash_rows: list[tuple[str, str]] = []
        sources: set[Path] = set()
        names: set[str] = set()
        for path in files:
            payload = json.loads(path.read_text(encoding="utf-8"))
            metadata = payload.get("metadata", {})
            if metadata.get("model_tag") != tag:
                raise ValueError(f"model tag mismatch in {path}")
            source = Path(str(metadata.get("base_request_json", "")))
            if not source:
                raise ValueError(f"base_request_json missing in {path}")
            sources.add(source.resolve())
            names.add(path.name.split(f"_{tag}.request.json", 1)[0])
            rel = relative(path, repo)
            file_hash = sha256(path)
            outputs.append(rel)
            output_hash_rows.append((rel, file_hash))
            model_hash_rows.append((rel, file_hash))
        per_model_counts[tag] = len(files)
        per_model_digests[tag] = set_digest(model_hash_rows)
        source_sets.append(sources)
        filename_sets.append(names)
        model = registry_models[tag]
        model_records.append(
            {
                "tag": tag,
                "vendor": model.get("vendor"),
                "model_id": model.get("model_id"),
                "api_shape": model.get("api_shape", registry.get("provider", {}).get("api_shape")),
                "verified": bool(model.get("verified", False)),
            }
        )

    if len(set(per_model_counts.values())) != 1:
        raise ValueError(f"per-model request counts differ: {per_model_counts}")
    if any(values != source_sets[0] for values in source_sets[1:]):
        raise ValueError("models do not share the same base-request set")
    if any(values != filename_sets[0] for values in filename_sets[1:]):
        raise ValueError("models do not share the same batch-name set")

    source_hash_rows = [(relative(path, repo), sha256(path)) for path in sorted(source_sets[0])]
    return {
        "manifest_version": 2,
        "run_scope": "five_model_full_payload_inventory",
        "provider": registry.get("provider", {}),
        "registry": {
            "path": relative(registry_path, repo),
            "sha256": sha256(registry_path),
        },
        "models": model_records,
        "model_tags": [row["tag"] for row in model_records],
        "request_count": len(source_sets[0]),
        "output_count": len(outputs),
        "per_model_output_counts": per_model_counts,
        "source_request_set_sha256": set_digest(source_hash_rows),
        "output_set_sha256": set_digest(output_hash_rows),
        "per_model_output_set_sha256": per_model_digests,
        "source_requests": [name for name, _ in sorted(source_hash_rows)],
        "outputs": sorted(outputs),
        "reconstruction": {
            "method": "read_existing_payload_files_and_verify_model_metadata",
            "model_or_api_calls": 0,
            "note": "Rebuilt after a three-model partial payload build overwrote the former full-run manifest.",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--registry-json", type=Path, required=True)
    args = parser.parse_args()
    manifest = build_manifest(args.repo_root.resolve(), args.output_dir.resolve(), args.registry_json.resolve())
    path = args.output_dir.resolve() / "model_payload_manifest.json"
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({key: manifest[key] for key in ["model_tags", "request_count", "output_count", "per_model_output_counts", "output_set_sha256"]}, indent=2))


if __name__ == "__main__":
    main()
