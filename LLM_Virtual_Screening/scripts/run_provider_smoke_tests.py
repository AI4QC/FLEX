"""Run tiny provider/model smoke tests through the configured registry.

This script sends one short JSON-only request per selected model. It is meant
to distinguish provider routing/model-ID/API-key problems from failures caused
by the large 100-card virtual-screening payloads.

API keys are read from environment variables only and are never printed.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

if __package__ or __name__ != "__main__":
    from LLM_Virtual_Screening.scripts import build_model_payloads, run_prompt_sweep
else:
    import build_model_payloads
    import run_prompt_sweep


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REGISTRY = build_model_payloads.DEFAULT_REGISTRY
DEFAULT_REPORT_DIR = ROOT / "LLM_Virtual_Screening/reports/prompt_runs"


def smoke_base_payload(max_tokens: int) -> dict[str, Any]:
    max_tokens = max(max_tokens, 2048)
    return {
        "model": "registry-will-override",
        "temperature": 0.0,
        "top_p": 1.0,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
        "thinking": {"type": "disabled"},
        "messages": [
            {
                "role": "system",
                "content": "Return one compact JSON object only. Do not include Markdown.",
            },
            {
                "role": "user",
                "content": 'Provider smoke test. Return exactly {"ok":true,"message":"ready"}.',
            },
        ],
        "metadata": {
            "smoke_test": True,
            "expected_output_schema": "LLM_Virtual_Screening/schemas/provider_smoke.schema.json",
        },
    }


def smoke_model_config(model: dict[str, Any]) -> dict[str, Any]:
    """Keep provider strict JSON while removing candidate-only constraints."""
    result = dict(model)
    result["bind_candidate_identity_schema"] = False
    result["append_candidate_id_whitelist"] = False
    result.pop("final_output_guardrail", None)
    result.pop("final_output_guardrail_id", None)
    return result


def fallback_args(args: argparse.Namespace) -> SimpleNamespace:
    return SimpleNamespace(
        routes=args.routes,
        dry_run=args.dry_run,
        api_key_env="",
        api_shape=run_prompt_sweep.DEFAULT_API_SHAPE,
        base_url=run_prompt_sweep.DEFAULT_BASE_URL,
        endpoint=run_prompt_sweep.DEFAULT_ENDPOINT,
    )


def parse_models(raw_models: list[str] | None) -> list[str] | None:
    if not raw_models:
        return None
    tags: list[str] = []
    for item in raw_models:
        tags.extend(part.strip() for part in item.split(",") if part.strip())
    return tags or None


def compact_target(config: dict[str, Any]) -> str:
    aliases = config.get("api_key_env_aliases") or []
    alias_label = f"; aliases={','.join(aliases)}" if aliases else ""
    return f"{config['api_shape']} {config['url']} ({config['api_key_env']}{alias_label})"


def build_api_request_preview(payload: dict[str, Any], config: dict[str, Any], stream: bool) -> dict[str, Any]:
    payload = run_prompt_sweep.payload_for_route(payload, config)
    api_shape = config["api_shape"]
    if api_shape == "openai_chat_completions":
        return run_prompt_sweep.build_chat_completion_request_payload(
            payload,
            stream,
            config.get("omit_request_fields"),
            config.get("extra_request_fields"),
            bool(config.get("copy_max_tokens_to_max_completion_tokens")),
        )
    if api_shape == "openai_responses":
        request = run_prompt_sweep.build_openai_responses_payload(payload, stream)
        request.update(config.get("extra_request_fields") or {})
        return request
    if api_shape == "anthropic_messages":
        return run_prompt_sweep.build_anthropic_messages_payload(
            payload,
            stream,
            config.get("preserve_request_fields"),
            bool(config.get("anthropic_content_blocks")),
        )
    if api_shape in {"gemini_generate_content", "gemini_stream_generate_content"}:
        return run_prompt_sweep.build_gemini_generate_content_payload(
            payload,
            response_mime_type=config.get("gemini_response_mime_type"),
            thinking_level=config.get("gemini_thinking_level"),
            thinking_budget=config.get("gemini_thinking_budget"),
        )
    return {"unsupported_api_shape": api_shape}


def run_smoke_for_model(
    provider: dict[str, Any],
    model: dict[str, Any],
    args: argparse.Namespace,
    run_dir: Path,
) -> tuple[str, bool, str]:
    payload = build_model_payloads.build_payload(
        smoke_base_payload(args.max_tokens),
        Path("provider_smoke.request.json"),
        provider,
        smoke_model_config(model),
    )
    payload["max_tokens"] = args.max_tokens
    config = run_prompt_sweep.api_config_from_payload(payload, fallback_args(args))
    tag = str(model["tag"])
    model_dir = run_dir / tag
    model_dir.mkdir(parents=True, exist_ok=True)
    request_path = model_dir / "request.json"
    preview_path = model_dir / "api_request_preview.json"
    raw_path = model_dir / "raw_response.json"
    selection_path = model_dir / "selection.json"
    error_path = model_dir / "error.txt"
    success_path = model_dir / "success.json"
    stream = bool(config["stream"]) if config.get("stream") is not None else args.stream
    config_hash = run_prompt_sweep.api_config_sha256(config, stream) if args.routes is not None else None
    request_json = json.dumps(payload, indent=2, ensure_ascii=False)
    if (
        not args.dry_run
        and not args.rerun_successful
        and run_prompt_sweep.success_manifest_is_valid(success_path, allow_skipped=True, config_hash=config_hash)
        and request_path.read_text(encoding="utf-8") == request_json
    ):
        return tag, True, f"skipped; success={success_path}"

    request_path.write_text(request_json, encoding="utf-8")
    preview_path.write_text(
        json.dumps(build_api_request_preview(payload, config, stream), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    if args.dry_run:
        return tag, True, compact_target(config)

    key_info = "missing"
    try:
        api_key_env, api_key = run_prompt_sweep.resolve_api_key_from_env(config)
        key_info = f"{api_key_env} {run_prompt_sweep.api_key_public_fingerprint(api_key)}"
        response = run_prompt_sweep.post_model_request(payload, api_key, config, args.timeout_sec, stream)
        raw_path.write_text(json.dumps(response, indent=2, ensure_ascii=False), encoding="utf-8")
        selection = run_prompt_sweep.extract_content_json(response)
        if selection is None:
            raise RuntimeError(f"smoke response did not contain parseable JSON; raw={raw_path}")
        selection_path.write_text(json.dumps(selection, indent=2, ensure_ascii=False), encoding="utf-8")
        ok = selection.get("ok") is True
        if not ok:
            raise RuntimeError(f"smoke JSON parsed but ok=true was not returned; selection={selection_path}")
        run_prompt_sweep.write_success_manifest(
            success_path,
            request_path,
            1,
            tag,
            selection_path,
            raw_path,
            model_dir,
            "skipped",
            config_hash=config_hash,
        )
        return tag, True, f"ok; selection={selection_path}"
    except Exception as exc:  # noqa: BLE001 - keep all model smoke tests independent.
        message = f"{compact_target(config)}\nkey_info={key_info}\n{exc}"
        error_path.write_text(message, encoding="utf-8")
        return tag, False, f"error={error_path}; message={exc}"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry-json", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--routes-json", type=Path, help="Local endpoint configuration by model tag.")
    parser.add_argument("--models", nargs="*", default=None, help="Optional model tags; comma-separated is allowed.")
    parser.add_argument("--tag", default=None, help="Output tag. Defaults to timestamped provider_smoke_<UTC>.")
    parser.add_argument("--report-root", type=Path, default=DEFAULT_REPORT_DIR)
    parser.add_argument("--timeout-sec", type=int, default=180)
    parser.add_argument("--max-tokens", type=int, default=1024)
    parser.add_argument("--stream", dest="stream", action="store_true", default=True)
    parser.add_argument("--no-stream", dest="stream", action="store_false")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--rerun-successful", action="store_true", help="Re-run smoke items even if a success manifest already exists.")
    parser.add_argument(
        "--allow-unverified-models",
        action="store_true",
        help="Required while registry entries still have verified=false.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    args.routes = run_prompt_sweep.load_routes(args.routes_json) if args.routes_json else None
    provider, by_tag = build_model_payloads.load_registry(args.registry_json)
    models = build_model_payloads.select_models(by_tag, parse_models(args.models))
    unverified = [str(model["tag"]) for model in models if not bool(model.get("verified", False))]
    if unverified and not args.allow_unverified_models:
        raise SystemExit(
            "Refusing smoke tests for unverified model tag(s): "
            f"{', '.join(unverified)}. Pass --allow-unverified-models after manual approval."
        )

    tag = args.tag or "provider_smoke_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = args.report_root / tag
    run_dir.mkdir(parents=True, exist_ok=True)

    print(f"Provider smoke test: {tag}")
    print(f"Registry: {args.registry_json}")
    print(f"Models: {', '.join(str(model['tag']) for model in models)}")
    print(f"Dry run: {bool(args.dry_run)}")
    print(f"Rerun successful requests: {bool(args.rerun_successful)}")

    failures = 0
    results: list[dict[str, Any]] = []
    for model in models:
        tag_name, ok, detail = run_smoke_for_model(provider, model, args, run_dir)
        failures += 0 if ok else 1
        print(f"  {tag_name}: {'PASS' if ok else 'FAIL'} - {detail}")
        results.append({"model_tag": tag_name, "ok": ok, "detail": detail})

    (run_dir / "smoke_summary.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    if failures:
        raise SystemExit(f"{failures} provider smoke test(s) failed")


if __name__ == "__main__":
    main()
