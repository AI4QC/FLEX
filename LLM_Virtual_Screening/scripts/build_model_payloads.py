"""Build per-model request payload copies from neutral base payloads.

Apply model IDs, sampling settings, and output constraints from a local
registry. Configure endpoints separately when running the requests.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REGISTRY = ROOT / "LLM_Virtual_Screening/configs/model_registry.json"
DEFAULT_REQUEST_DIR = ROOT / "LLM_Virtual_Screening/data/prompt_payloads"
DEFAULT_OUTPUT_DIR = ROOT / "LLM_Virtual_Screening/data/prompt_payloads/model_runs"

FINAL_OUTPUT_GUARDRAILS = {
    "concise_json": (
        "Transport reliability: complete one valid JSON object before elaborating. Keep every "
        "rationale or risk to one concise sentence, evidence_used to at most 3 short items, "
        "missing_evidence to at most 2 short items, rejected_or_deprioritized_patterns to at most 3 "
        "short items, and P4 innovation_hypotheses to at most 2 items. Preserve all schema-required "
        "keys, candidate ranking rules, scores and scientific criteria, and close every JSON array "
        "and object."
    ),
    "candidate_identity": (
        "Final output validation before responding: use only candidate_id values printed in the "
        "current Candidate cards above and treat each candidate_id plus smiles as one indivisible "
        "copied pair. Never invent, alter, canonicalize, suffix, sequence, echo, replace, or add "
        "placeholder IDs. Return 12 to 20 distinct candidates with consecutive ranks and exact schema "
        "keys and enum values. Common failure audit: every candidate must use the required key "
        "main_mechanism, never primary_mechanism; the number of unique candidate_id values must equal "
        "the candidate array length; every smiles must be the verbatim value paired with that same "
        "ID. If uncertain, omit that candidate and choose another current-card candidate."
    ),
}


def filesystem_path(path: Path) -> Path:
    resolved = path.resolve()
    if os.name != "nt":
        return resolved
    text = str(resolved)
    if text.startswith("\\\\?\\"):
        return Path(text)
    if text.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + text.lstrip("\\"))
    return Path("\\\\?\\" + text)


def write_json(path: Path, data: Any) -> None:
    filesystem_path(path.parent).mkdir(parents=True, exist_ok=True)
    filesystem_path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(filesystem_path(path).read_text(encoding="utf-8"))


def natural_key(path: Path) -> list[int | str]:
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", path.name)]


def load_request_list(path: Path) -> list[str]:
    values: list[str] = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        value = line.strip()
        if value and not value.startswith("#"):
            values.append(value)
    if not values:
        raise ValueError(f"request list is empty: {path}")
    return values


def request_paths(
    request_dir: Path,
    request_glob: str,
    request_json: list[str] | None,
    request_list: Path | None = None,
) -> list[Path]:
    if request_json:
        paths = [Path(path) for path in request_json]
    elif request_list is not None:
        paths = [Path(path) for path in load_request_list(request_list)]
    else:
        paths = sorted(request_dir.glob(request_glob), key=natural_key)
    missing = [path for path in paths if not filesystem_path(path).exists()]
    if missing:
        raise FileNotFoundError(f"missing request payloads: {missing}")
    if not paths:
        raise FileNotFoundError(f"no request payloads matched {request_glob!r} in {request_dir}")
    return paths


def load_registry(path: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    registry = load_json(path)
    provider = registry.get("provider")
    models = registry.get("models")
    if not isinstance(provider, dict):
        raise ValueError("registry missing object field: provider")
    if not isinstance(models, list) or not models:
        raise ValueError("registry missing non-empty list field: models")

    by_tag: dict[str, dict[str, Any]] = {}
    for model in models:
        if not isinstance(model, dict):
            raise ValueError("each registry model must be an object")
        tag = str(model.get("tag", "")).strip()
        model_id = str(model.get("model_id", "")).strip()
        if not tag or not model_id:
            raise ValueError(f"registry model missing tag or model_id: {model}")
        if tag in by_tag:
            raise ValueError(f"duplicate registry model tag: {tag}")
        by_tag[tag] = model
    return provider, by_tag


def select_models(by_tag: dict[str, dict[str, Any]], tags: list[str] | None) -> list[dict[str, Any]]:
    if not tags:
        return list(by_tag.values())
    missing = [tag for tag in tags if tag not in by_tag]
    if missing:
        raise ValueError(f"model tag(s) not found in registry: {missing}")
    return [by_tag[tag] for tag in tags]


def model_output_name(base_request: Path, tag: str, compact: bool = False) -> str:
    if compact:
        match = re.search(r"_p(?P<part>\d+)_t(?P<temp>\d+p\d+)", base_request.name)
        if match:
            part = int(match.group("part"))
            return f"p{part:03d}_{tag}.request.json"
        return f"{base_request.stem}_{tag}.request.json"
    if base_request.name.endswith(".request.json"):
        stem = base_request.name[: -len(".request.json")]
    else:
        stem = base_request.stem
    return f"{stem}_{tag}.request.json"


def model_provider_value(provider: dict[str, Any], model: dict[str, Any], key: str, default: Any = None) -> Any:
    if model.get(key) is not None:
        return model.get(key)
    return provider.get(key, default)


def candidate_batch_identities(metadata: dict[str, Any], base_request: Path) -> tuple[list[str], list[str]]:
    batch_value = metadata.get("candidate_batch_jsonl")
    if not isinstance(batch_value, str) or not batch_value.strip():
        raise ValueError(f"candidate-bound schema requires candidate_batch_jsonl: {base_request}")
    batch_path = Path(batch_value)
    if not batch_path.is_absolute():
        batch_path = ROOT / batch_path
    cards = [
        json.loads(line)
        for line in filesystem_path(batch_path).read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    candidate_ids = [str(card["candidate_id"]) for card in cards]
    smiles = [str(card["smiles"]) for card in cards]
    if len(candidate_ids) != len(set(candidate_ids)) or len(smiles) != len(set(smiles)):
        raise ValueError(f"candidate-bound schema requires unique candidate IDs and SMILES: {batch_path}")
    return candidate_ids, smiles


def bind_schema_to_candidate_batch(schema: dict[str, Any], metadata: dict[str, Any], base_request: Path) -> None:
    candidate_ids, smiles = candidate_batch_identities(metadata, base_request)
    candidate_properties = schema["properties"]["candidates"]["items"]["properties"]
    candidate_properties["candidate_id"]["enum"] = candidate_ids
    candidate_properties["smiles"]["enum"] = smiles
    innovation = schema.get("properties", {}).get("innovation_hypotheses")
    if isinstance(innovation, dict):
        innovation["items"]["properties"]["candidate_id"]["enum"] = candidate_ids


def build_payload(base_payload: dict[str, Any], base_request: Path, provider: dict[str, Any], model: dict[str, Any]) -> dict[str, Any]:
    payload = dict(base_payload)
    payload["model"] = model["model_id"]
    if "sampling" in model:
        for field in ("temperature", "top_p"):
            payload.pop(field, None)
        payload.update(model["sampling"])
    provider_name = model_provider_value(provider, model, "provider", provider.get("name"))
    base_url = model_provider_value(provider, model, "base_url")
    endpoint = model_provider_value(provider, model, "endpoint")
    api_key_env = model_provider_value(provider, model, "api_key_env")
    api_shape = model_provider_value(provider, model, "api_shape")
    stream = model_provider_value(provider, model, "stream")
    optional_metadata_keys = [
        "anthropic_auth_style",
        "anthropic_content_blocks",
        "anthropic_send_version",
        "anthropic_version",
        "api_key_env_aliases",
        "copy_max_tokens_to_max_completion_tokens",
        "extra_request_fields",
        "extra_request_headers",
        "gemini_response_mime_type",
        "gemini_send_key_query",
        "gemini_thinking_budget",
        "gemini_thinking_level",
        "ignore_environment_proxy",
        "omit_request_fields",
        "preserve_request_fields",
        "user_agent",
    ]
    metadata = payload.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    metadata = dict(metadata)
    if "sampling" in model:
        metadata.pop("temperature", None)
        metadata.update(model["sampling"])
    metadata.update(
        {
            "provider": provider_name,
            "provider_base_url": base_url,
            "provider_endpoint": endpoint,
            "api_key_env": api_key_env,
            "api_shape": api_shape,
            "model_tag": model.get("tag"),
            "model_vendor": model.get("vendor"),
            "model_id": model.get("model_id"),
            "model_verified": bool(model.get("verified", False)),
            "base_request_json": str(base_request),
        }
    )
    for key in ("provider_base_url", "provider_endpoint", "api_key_env", "api_shape"):
        if metadata[key] is None:
            del metadata[key]
    if model.get("strict_json_schema"):
        schema_value = metadata.get("expected_output_schema")
        if not isinstance(schema_value, str) or not schema_value.strip():
            raise ValueError(f"strict_json_schema requires expected_output_schema: {base_request}")
        schema_path = Path(schema_value)
        if not schema_path.is_absolute():
            schema_path = ROOT / schema_path
        schema = load_json(schema_path)
        if model.get("bind_candidate_identity_schema"):
            bind_schema_to_candidate_batch(schema, metadata, base_request)
            metadata["candidate_identity_schema_bound"] = True
        schema_name = re.sub(r"[^A-Za-z0-9_-]+", "_", str(metadata.get("prompt_id") or "selection"))
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": schema_name, "strict": True, "schema": schema},
        }
        metadata["structured_output_mode"] = "json_schema_strict"
    final_guardrail = model.get("final_output_guardrail")
    if model.get("final_output_guardrail_id"):
        final_guardrail = FINAL_OUTPUT_GUARDRAILS[model["final_output_guardrail_id"]]
    if final_guardrail:
        messages = [dict(message) for message in payload.get("messages", [])]
        if not messages or messages[-1].get("role") != "user":
            raise ValueError(f"final_output_guardrail requires a final user message: {base_request}")
        messages[-1]["content"] = str(messages[-1].get("content", "")).rstrip() + "\n\n" + str(final_guardrail).strip()
        payload["messages"] = messages
        metadata["final_output_guardrail_applied"] = True
    if model.get("append_candidate_id_whitelist"):
        candidate_ids, _ = candidate_batch_identities(metadata, base_request)
        messages = [dict(message) for message in payload.get("messages", [])]
        if not messages or messages[-1].get("role") != "user":
            raise ValueError(f"candidate ID whitelist requires a final user message: {base_request}")
        whitelist = "Allowed candidate_id whitelist for this response (copy exactly; no other ID is valid): " + ", ".join(candidate_ids)
        messages[-1]["content"] = str(messages[-1].get("content", "")).rstrip() + "\n" + whitelist
        payload["messages"] = messages
        metadata["candidate_id_whitelist_appended"] = True
    if stream is not None:
        metadata["stream"] = bool(stream)
    for key in optional_metadata_keys:
        value = model_provider_value(provider, model, key)
        if value is not None:
            metadata[key] = value
    if model.get("notes"):
        metadata["model_registry_notes"] = model["notes"]
    payload["metadata"] = metadata
    if model.get("max_tokens") is not None:
        payload["max_tokens"] = model["max_tokens"]
    return payload


def write_manifest(
    path: Path,
    provider: dict[str, Any],
    models: list[dict[str, Any]],
    requests: list[Path],
    outputs: list[Path],
    allow_unverified_models: bool,
) -> None:
    manifest = {
        "provider": provider,
        "model_tags": [model["tag"] for model in models],
        "request_count": len(requests),
        "output_count": len(outputs),
        "allow_unverified_models": allow_unverified_models,
        "source_requests": [str(path) for path in requests],
        "outputs": [str(path) for path in outputs],
    }
    write_json(path, manifest)


def manifest_name(all_tags: set[str], selected_tags: set[str]) -> str:
    """Keep partial payload builds from overwriting the full-run manifest."""
    if selected_tags == all_tags:
        return "model_payload_manifest.json"
    suffix = "_".join(sorted(selected_tags))
    return f"model_payload_manifest_{suffix}.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry-json", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--request-json", nargs="*", default=None)
    parser.add_argument(
        "--request-list",
        type=Path,
        default=None,
        help="Text file containing one request JSON path per line. Use this for large batches on Windows.",
    )
    parser.add_argument("--request-dir", type=Path, default=DEFAULT_REQUEST_DIR)
    parser.add_argument("--request-glob", default="li_full_v6_*_p*_t0p5.request.json")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--models", nargs="*", default=None, help="Optional model tags to build.")
    parser.add_argument(
        "--allow-unverified-models",
        action="store_true",
        help="Allow registry entries whose current provider model IDs have not been verified.",
    )
    parser.add_argument(
        "--compact-names",
        action="store_true",
        help="Use short per-model payload filenames to avoid Windows long-path failures.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print resolved work without writing payload files.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    provider, by_tag = load_registry(args.registry_json)
    models = select_models(by_tag, args.models)
    unverified = [model["tag"] for model in models if not bool(model.get("verified", False))]
    if unverified and not args.allow_unverified_models:
        raise SystemExit(
            "Refusing to build payloads for unverified model tag(s): "
            f"{', '.join(unverified)}. Confirm current provider model IDs first or pass "
            "--allow-unverified-models for local dry-run only."
        )

    if args.request_json and args.request_list is not None:
        raise ValueError("use either --request-json or --request-list, not both")
    requests = request_paths(args.request_dir, args.request_glob, args.request_json, args.request_list)
    provider_target = ""
    if provider.get("base_url") and provider.get("endpoint"):
        provider_target = f" {provider.get('base_url')}{provider.get('endpoint')}"
    elif provider.get("api_shape") == "mixed":
        provider_target = " mixed model-level routes"
    print(f"Registry: {args.registry_json}{provider_target}")
    print(f"Models: {', '.join(str(model['tag']) for model in models)}")
    print(f"Base request count: {len(requests)}")

    outputs: list[Path] = []
    for model in models:
        model_dir = args.output_dir / str(model["tag"])
        for request_path in requests:
            output_path = model_dir / model_output_name(request_path, str(model["tag"]), args.compact_names)
            outputs.append(output_path)
            if not args.dry_run:
                filesystem_path(model_dir).mkdir(parents=True, exist_ok=True)
                payload = build_payload(load_json(request_path), request_path, provider, model)
                write_json(output_path, payload)

    if not args.dry_run:
        filesystem_path(args.output_dir).mkdir(parents=True, exist_ok=True)
        write_manifest(
            args.output_dir
            / manifest_name(set(by_tag), {str(model["tag"]) for model in models}),
            provider,
            models,
            requests,
            outputs,
            args.allow_unverified_models,
        )

    print(f"Per-model request count: {len(outputs)}")
    for output in outputs[:20]:
        print(f"  {output}")
    if len(outputs) > 20:
        print(f"  ... {len(outputs) - 20} more")


if __name__ == "__main__":
    main()
