"""Run prepared virtual-screening requests with user-configured API endpoints.

This script reads API keys from environment variables only. It does not read or
write credential files, and it never prints keys.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import threading
import time
from collections import Counter, OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[2]

DEFAULT_REQUEST_DIR = ROOT / "LLM_Virtual_Screening/data/prompt_payloads"
DEFAULT_REPORT_DIR = ROOT / "LLM_Virtual_Screening/reports/prompt_runs"
DEFAULT_VALIDATION_DIR = ROOT / "LLM_Virtual_Screening/reports/validation"
DEFAULT_BATCH = ROOT / "LLM_Virtual_Screening/data/prompt_batches/li50.jsonl"
DEFAULT_BATCH_DIR = ROOT / "LLM_Virtual_Screening/data/prompt_batches"
DEFAULT_BASE_URL = ""
DEFAULT_ENDPOINT = "/chat/completions"
DEFAULT_API_SHAPE = "openai_chat_completions"
API_SHAPES = {
    "anthropic_messages",
    "gemini_generate_content",
    "gemini_stream_generate_content",
    "openai_chat_completions",
    "openai_responses",
}
ROUTE_FIELDS = {
    "anthropic_auth_style",
    "anthropic_content_blocks",
    "anthropic_send_version",
    "anthropic_version",
    "api_key_env",
    "api_key_env_aliases",
    "api_shape",
    "base_url",
    "copy_max_tokens_to_max_completion_tokens",
    "endpoint",
    "extra_request_fields",
    "gemini_response_mime_type",
    "gemini_send_key_query",
    "gemini_thinking_budget",
    "gemini_thinking_level",
    "ignore_environment_proxy",
    "model_id",
    "notes",
    "omit_request_fields",
    "preserve_request_fields",
    "stream",
    "user_agent",
}
DEFAULT_ANTHROPIC_VERSION = "2023-06-01"
REASONING_STREAM_KEYS = {"reasoning", "reasoning_content", "reasoning_details", "reasoning_text"}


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


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(filesystem_path(path).read_text(encoding="utf-8"))


def load_request_list(path: Path) -> list[Path]:
    values = [
        Path(line.strip())
        for line in filesystem_path(path).read_text(encoding="utf-8-sig").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if not values:
        raise ValueError(f"request list is empty: {path}")
    return values


def request_paths(args: argparse.Namespace) -> list[Path]:
    request_list = getattr(args, "request_list", None)
    if args.request_json and request_list is not None:
        raise ValueError("use either --request-json or --request-list, not both")
    if args.request_json:
        paths = [Path(path) for path in args.request_json]
    elif request_list is not None:
        paths = load_request_list(request_list)
    else:
        paths = sorted(args.request_dir.glob(args.request_glob))
    missing = [path for path in paths if not filesystem_path(path).exists()]
    if missing:
        raise FileNotFoundError(f"missing request payloads: {missing}")
    if not paths:
        raise FileNotFoundError(f"no request payloads matched {args.request_glob!r} in {args.request_dir}")
    return paths


def validate_payloads_safe_for_api(paths: list[Path], allow_unverified_models: bool) -> None:
    unsafe: list[str] = []
    for path in paths:
        payload = load_json(path)
        model = str(payload.get("model", "")).strip()
        metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
        model_verified = metadata.get("model_verified")
        if model.startswith("replace-with-current-") or model_verified is False:
            unsafe.append(str(path))
    if unsafe and not allow_unverified_models:
        preview = "\n  ".join(unsafe[:10])
        suffix = f"\n  ... {len(unsafe) - 10} more" if len(unsafe) > 10 else ""
        raise SystemExit(
            "Refusing to call API with unverified model payload(s). Confirm current provider model IDs "
            f"or pass --allow-unverified-models only after manual approval:\n  {preview}{suffix}"
        )


def metadata_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    metadata = payload.get("metadata")
    return metadata if isinstance(metadata, dict) else {}


def model_tag_from_payload(payload: dict[str, Any], request_path: Path | None = None) -> str:
    metadata = metadata_from_payload(payload)
    tag = str(metadata.get("model_tag", "")).strip()
    if tag:
        return tag
    if request_path is not None and request_path.parent.name:
        parent = request_path.parent.name
        if parent not in {".", "prompt_payloads"}:
            return parent
    return "default"


def render_endpoint(endpoint: str, model: str) -> str:
    return endpoint.replace("{model}", model)


def optional_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
    return None


def optional_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def optional_string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return []


def optional_dict(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def optional_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        if text:
            return int(text)
    return None


def clean_api_key_value(api_key_env: str, value: str) -> str:
    key = value.strip()
    if not key:
        raise RuntimeError(f"{api_key_env} is empty after trimming whitespace")
    if len(key) >= 2 and key[0] == key[-1] and key[0] in {"'", '"', "`"}:
        raise RuntimeError(
            f"{api_key_env} appears to include wrapping quote characters. "
            "Assign the token value without copying literal quotes into the environment variable."
        )
    if key in {"...", "xxx", "XXX", "sk-xxx", "sk-XXX", "<key>", "<api-key>", "YOUR_API_KEY"}:
        raise RuntimeError(f"{api_key_env} still looks like a placeholder value")
    try:
        key.encode("ascii")
    except UnicodeEncodeError as exc:
        raise RuntimeError(
            f"{api_key_env} contains non-ASCII characters. Paste the real provider API key, "
            "not placeholder text such as Chinese instructions."
        ) from exc
    if any(ch.isspace() or ord(ch) < 33 or ord(ch) > 126 for ch in key):
        raise RuntimeError(f"{api_key_env} contains whitespace or non-printable characters")
    return key


def api_key_public_fingerprint(value: str) -> str:
    key = value.strip()
    if not key:
        return "missing"
    digest = hashlib.sha256(key.encode("utf-8", errors="replace")).hexdigest()[:12]
    return f"len={len(key)} sha256_12={digest}"


def api_key_env_candidates(config: dict[str, Any]) -> list[str]:
    names: list[str] = []
    for name in [config.get("api_key_env"), *optional_string_list(config.get("api_key_env_aliases"))]:
        clean_name = str(name or "").strip()
        if clean_name and clean_name not in names:
            names.append(clean_name)
    return names


def api_key_env_requirement(config: dict[str, Any]) -> str:
    names = api_key_env_candidates(config)
    if not names:
        return "<missing api_key_env>"
    if len(names) == 1:
        return names[0]
    return f"{names[0]} (aliases: {', '.join(names[1:])})"


def api_key_env_source(config: dict[str, Any]) -> str | None:
    for name in api_key_env_candidates(config):
        if os.environ.get(name, ""):
            return name
    return None


def resolve_api_key_from_env(config: dict[str, Any]) -> tuple[str, str]:
    for name in api_key_env_candidates(config):
        raw_value = os.environ.get(name, "")
        if raw_value:
            return name, clean_api_key_value(name, raw_value)
    raise RuntimeError(f"{api_key_env_requirement(config)} is not set")


def load_routes(path: Path) -> dict[str, dict[str, Any]]:
    routes = load_json(path).get("routes")
    if not isinstance(routes, dict) or not routes:
        raise ValueError("routes JSON must contain a non-empty routes object keyed by model tag")
    for tag, route in routes.items():
        if not isinstance(route, dict) or set(route).difference(ROUTE_FIELDS):
            raise ValueError(f"route for {tag} contains unsupported fields")
        for field in ("base_url", "endpoint", "api_key_env", "api_shape"):
            if not optional_string(route.get(field)):
                raise ValueError(f"route for {tag} requires {field}")
        if route["api_shape"] not in API_SHAPES:
            raise ValueError(f"route for {tag} has unsupported api_shape")
        if "model_id" in route and not optional_string(route["model_id"]):
            raise ValueError(f"route for {tag} requires a non-empty model_id when provided")
    return routes


def api_config_from_payload(payload: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    metadata = metadata_from_payload(payload)
    routes = getattr(args, "routes", None)
    route = {}
    if routes is not None:
        tag = model_tag_from_payload(payload)
        if tag not in routes:
            raise ValueError(f"no route configured for model tag {tag!r}")
        route = routes[tag]
        metadata = {
            **route,
            "provider_base_url": route["base_url"],
            "provider_endpoint": route["endpoint"],
        }
    model = str(route.get("model_id") or payload.get("model", "")).strip()
    base_url = str(metadata.get("provider_base_url") or args.base_url).strip()
    endpoint = str(metadata.get("provider_endpoint") or args.endpoint).strip()
    api_key_env = str(metadata.get("api_key_env") or args.api_key_env).strip()
    api_shape = str(metadata.get("api_shape") or args.api_shape).strip()
    stream_override = optional_bool(metadata.get("stream"))
    gemini_send_key_query = optional_bool(metadata.get("gemini_send_key_query"))
    if not base_url:
        raise ValueError("Configure an API base URL with --routes-json or --base-url")
    if not endpoint:
        raise ValueError("API endpoint is empty")
    if not api_key_env:
        raise ValueError("Configure an API key environment variable with --routes-json or --api-key-env")
    endpoint = render_endpoint(endpoint, model)
    if routes is not None and (urlsplit(base_url).query or urlsplit(base_url).fragment):
        raise ValueError("API base URL must not include a query string or fragment")
    url = base_url.rstrip("/") + "/" + endpoint.lstrip("/")
    parsed_url = urlsplit(url)
    if (
        parsed_url.scheme not in {"http", "https"}
        or not parsed_url.hostname
        or parsed_url.username
        or parsed_url.password
    ):
        raise ValueError("API URL must be an HTTP(S) URL without embedded credentials")
    if not getattr(args, "dry_run", False) and parsed_url.hostname.endswith(".example.invalid"):
        raise ValueError("Replace the example API base URL with your endpoint before calling a model")
    return {
        "api_key_env": api_key_env,
        "model_id": model,
        "api_key_env_aliases": optional_string_list(metadata.get("api_key_env_aliases")),
        "api_shape": api_shape,
        "base_url": base_url,
        "endpoint": endpoint,
        "anthropic_auth_style": optional_string(metadata.get("anthropic_auth_style")),
        "anthropic_content_blocks": optional_bool(metadata.get("anthropic_content_blocks")),
        "anthropic_send_version": optional_bool(metadata.get("anthropic_send_version")),
        "anthropic_version": str(metadata.get("anthropic_version") or DEFAULT_ANTHROPIC_VERSION),
        "gemini_response_mime_type": optional_string(metadata.get("gemini_response_mime_type")),
        "gemini_send_key_query": bool(gemini_send_key_query),
        "gemini_thinking_level": optional_string(metadata.get("gemini_thinking_level")),
        "gemini_thinking_budget": optional_int(metadata.get("gemini_thinking_budget")),
        "ignore_environment_proxy": bool(optional_bool(metadata.get("ignore_environment_proxy"))),
        "extra_request_fields": optional_dict(metadata.get("extra_request_fields")),
        "extra_request_headers": optional_dict(metadata.get("extra_request_headers")),
        "copy_max_tokens_to_max_completion_tokens": bool(optional_bool(metadata.get("copy_max_tokens_to_max_completion_tokens"))),
        "omit_request_fields": optional_string_list(metadata.get("omit_request_fields")),
        "preserve_request_fields": optional_string_list(metadata.get("preserve_request_fields")),
        "stream": stream_override,
        "user_agent": optional_string(metadata.get("user_agent")),
        "url": url,
    }


def interleave_request_paths(paths: list[Path]) -> list[Path]:
    grouped: OrderedDict[str, list[Path]] = OrderedDict()
    for path in paths:
        try:
            tag = model_tag_from_payload(load_json(path), path)
        except Exception:  # noqa: BLE001 - keep ordering robust for setup errors later.
            tag = path.parent.name or "default"
        grouped.setdefault(tag, []).append(path)

    interleaved: list[Path] = []
    while any(grouped.values()):
        for group in grouped.values():
            if group:
                interleaved.append(group.pop(0))
    return interleaved


def effective_worker_count(
    total_jobs: int,
    totals_by_tag: Counter[str],
    workers: int,
    workers_per_model: int,
) -> int:
    if total_jobs < 1:
        return 0
    if workers_per_model > 0:
        return min(total_jobs, workers_per_model * max(1, len(totals_by_tag)))
    return min(total_jobs, workers)


def collect_api_configs(paths: list[Path], args: argparse.Namespace) -> list[dict[str, Any]]:
    configs: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for path in paths:
        payload = load_json(path)
        tag = model_tag_from_payload(payload, path)
        config = api_config_from_payload(payload, args)
        key = (tag, config["api_shape"], config["url"])
        if key in seen:
            continue
        seen.add(key)
        configs.append({"tag": tag, **config})
    return configs


def build_chat_completion_request_payload(
    payload: dict[str, Any],
    stream: bool,
    omit_fields: list[str] | None = None,
    extra_fields: dict[str, Any] | None = None,
    copy_max_tokens_to_max_completion_tokens: bool = False,
) -> dict[str, Any]:
    request_payload = dict(payload)
    request_payload.pop("metadata", None)
    for field in omit_fields or []:
        request_payload.pop(field, None)
    if copy_max_tokens_to_max_completion_tokens and request_payload.get("max_tokens") is not None:
        request_payload.setdefault("max_completion_tokens", request_payload["max_tokens"])
    if extra_fields:
        request_payload.update(extra_fields)
    if stream:
        request_payload["stream"] = True
    else:
        request_payload.pop("stream", None)
    return request_payload


def chat_completion_headers(api_key: str, user_agent: str | None = None) -> dict[str, str]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if user_agent:
        headers["User-Agent"] = user_agent
    return headers


def extract_stream_text_parts(event: dict[str, Any]) -> tuple[list[str], str | None]:
    parts: list[str] = []
    finish_reason: str | None = None

    choices = event.get("choices") or []
    if choices and isinstance(choices[0], dict):
        choice = choices[0]
        delta = choice.get("delta") if isinstance(choice.get("delta"), dict) else {}
        message = choice.get("message") if isinstance(choice.get("message"), dict) else {}
        for container in (delta, message, choice):
            for key in ("content", "text"):
                value = container.get(key) if isinstance(container, dict) else None
                if isinstance(value, str) and value:
                    parts.append(value)
        if choice.get("finish_reason"):
            finish_reason = str(choice["finish_reason"])

    delta = event.get("delta") if isinstance(event.get("delta"), dict) else {}
    if isinstance(delta.get("text"), str) and delta["text"]:
        parts.append(delta["text"])
    if isinstance(delta.get("content"), str) and delta["content"]:
        parts.append(delta["content"])
    if isinstance(event.get("content"), str) and event["content"]:
        parts.append(event["content"])
    if isinstance(event.get("text"), str) and event["text"]:
        parts.append(event["text"])
    if event.get("type") == "message_delta" and isinstance(delta.get("stop_reason"), str):
        finish_reason = delta["stop_reason"]
    if isinstance(event.get("finish_reason"), str):
        finish_reason = event["finish_reason"]
    return parts, finish_reason


def extract_stream_reasoning_parts(event: dict[str, Any]) -> list[str]:
    parts: list[str] = []

    def collect_from_value(value: Any) -> None:
        if isinstance(value, str) and value:
            parts.append(value)
        elif isinstance(value, list):
            for item in value:
                collect_from_value(item)
        elif isinstance(value, dict):
            text = value.get("text")
            if isinstance(text, str) and text:
                parts.append(text)
            for key in REASONING_STREAM_KEYS:
                if key in value:
                    collect_from_value(value[key])

    def collect_from_container(container: Any) -> None:
        if not isinstance(container, dict):
            return
        for key in REASONING_STREAM_KEYS:
            if key in container:
                collect_from_value(container[key])

    choices = event.get("choices") or []
    if choices and isinstance(choices[0], dict):
        choice = choices[0]
        collect_from_container(choice)
        collect_from_container(choice.get("delta"))
        collect_from_container(choice.get("message"))
    collect_from_container(event)
    collect_from_container(event.get("delta"))
    return parts


def reasoning_text_length(value: Any) -> int:
    if isinstance(value, str):
        return len(value)
    if isinstance(value, list):
        return sum(reasoning_text_length(item) for item in value)
    if isinstance(value, dict):
        total = 0
        text = value.get("text")
        if isinstance(text, str):
            total += len(text)
        for key in REASONING_STREAM_KEYS:
            if key in value:
                total += reasoning_text_length(value[key])
        return total
    return 0


def sanitize_stream_event_for_error(value: Any) -> Any:
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for key, item in value.items():
            if key in REASONING_STREAM_KEYS:
                sanitized[key] = f"<redacted reasoning {reasoning_text_length(item)} chars>"
            else:
                sanitized[key] = sanitize_stream_event_for_error(item)
        return sanitized
    if isinstance(value, list):
        return [sanitize_stream_event_for_error(item) for item in value]
    return value


def post_chat_completion(
    payload: dict[str, Any],
    api_key: str,
    config: dict[str, Any],
    timeout_sec: int,
    stream: bool,
) -> dict[str, Any]:
    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("The requests package is required for API calls in this runner.") from exc

    request_payload = build_chat_completion_request_payload(
        payload,
        stream,
        config.get("omit_request_fields"),
        config.get("extra_request_fields"),
        bool(config.get("copy_max_tokens_to_max_completion_tokens")),
    )

    request_kwargs = {
        "json": request_payload,
        "headers": chat_completion_headers(api_key, config.get("user_agent")),
        "timeout": timeout_sec,
        "stream": stream,
    }
    direct_session = None
    if stream and config.get("ignore_environment_proxy"):
        direct_session = requests.Session()
        direct_session.trust_env = False
        response = direct_session.post(config["url"], **request_kwargs)
    elif stream:
        response = requests.post(config["url"], **request_kwargs)
    else:
        with requests.Session() as session:
            session.trust_env = not bool(config.get("ignore_environment_proxy"))
            response = session.post(config["url"], **request_kwargs)
    if stream:
        if response.status_code >= 400:
            if direct_session is not None:
                direct_session.close()
            raise RuntimeError(f"HTTP {response.status_code}: {response.text}")
        content_parts: list[str] = []
        reasoning_parts: list[str] = []
        finish_reason = None
        chunk_count = 0
        event_samples: list[dict[str, Any]] = []
        try:
            for line in response.iter_lines(decode_unicode=True):
                if not line:
                    continue
                if not line.startswith("data:"):
                    continue
                data = line[len("data:") :].strip()
                if data == "[DONE]":
                    break
                chunk_count += 1
                try:
                    event = json.loads(data)
                except json.JSONDecodeError:
                    continue
                if len(event_samples) < 5:
                    event_samples.append(sanitize_stream_event_for_error(event))
                parts, event_finish_reason = extract_stream_text_parts(event)
                reasoning_parts.extend(extract_stream_reasoning_parts(event))
                content_parts.extend(parts)
                if event_finish_reason:
                    finish_reason = event_finish_reason
        except Exception:
            if direct_session is not None:
                direct_session.close()
            raise

        content = "".join(content_parts).strip()
        if not content:
            sample = json.dumps(event_samples, ensure_ascii=False)[:1200]
            reasoning_chars = len("".join(reasoning_parts))
            reasoning_note = (
                "; stream returned reasoning_content but no assistant content. "
                "Confirm thinking/reasoning is disabled for this model route"
                if reasoning_chars
                else ""
            )
            if direct_session is not None:
                direct_session.close()
            raise RuntimeError(
                "stream ended without assistant content; "
                f"chunks={chunk_count}; reasoning_chars={reasoning_chars}{reasoning_note}; "
                f"sample_events={sample}"
            )
        result = {
            "model": payload.get("model"),
            "stream": True,
            "stream_chunk_count": chunk_count,
            "stream_reasoning_chars": len("".join(reasoning_parts)),
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": finish_reason,
                }
            ],
        }
        if direct_session is not None:
            direct_session.close()
        return result

    text = response.text
    if not text.strip():
        raise RuntimeError(f"empty response body from API; HTTP status={response.status_code}")
    if response.status_code >= 400:
        raise RuntimeError(f"HTTP {response.status_code}: {text}")
    try:
        return response.json()
    except ValueError as exc:
        preview = text[:500].replace("\n", " ")
        raise RuntimeError(f"API response is not valid JSON: {preview}") from exc


def build_openai_responses_payload(payload: dict[str, Any], stream: bool) -> dict[str, Any]:
    system_parts: list[str] = []
    input_items: list[dict[str, Any]] = []
    for message in payload.get("messages") or []:
        if not isinstance(message, dict):
            continue
        role = str(message.get("role", "user")).strip().lower()
        content = str(message.get("content", "")).strip()
        if not content:
            continue
        if role in {"system", "developer"}:
            system_parts.append(content)
        else:
            input_items.append(
                {
                    "role": "assistant" if role == "assistant" else "user",
                    "content": [{"type": "input_text", "text": content}],
                }
            )
    request_payload: dict[str, Any] = {
        "model": payload.get("model"),
        "input": input_items,
        "stream": stream,
        "store": False,
    }
    if system_parts:
        request_payload["instructions"] = "\n\n".join(system_parts)
    if payload.get("max_tokens") is not None:
        request_payload["max_output_tokens"] = int(payload["max_tokens"])
    if payload.get("temperature") is not None:
        request_payload["temperature"] = payload["temperature"]
    if payload.get("top_p") is not None:
        request_payload["top_p"] = payload["top_p"]
    return request_payload


def response_output_text(response: dict[str, Any]) -> str:
    parts: list[str] = []
    for item in response.get("output") or []:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for content in item.get("content") or []:
            if isinstance(content, dict) and content.get("type") == "output_text":
                parts.append(str(content.get("text", "")))
    return "".join(parts).strip()


def post_openai_responses(
    payload: dict[str, Any],
    api_key: str,
    config: dict[str, Any],
    timeout_sec: int,
    stream: bool,
) -> dict[str, Any]:
    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("The requests package is required for API calls in this runner.") from exc

    request_payload = build_openai_responses_payload(payload, stream)
    request_payload.update(config.get("extra_request_fields") or {})
    headers = chat_completion_headers(api_key, config.get("user_agent"))
    headers["Accept"] = "text/event-stream" if stream else "application/json"
    headers.update({str(key): str(value) for key, value in (config.get("extra_request_headers") or {}).items()})
    session = requests.Session()
    session.trust_env = not bool(config.get("ignore_environment_proxy"))
    try:
        response = session.post(
            config["url"], json=request_payload, headers=headers, timeout=timeout_sec, stream=stream
        )
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text}")
        if not stream:
            raw = response.json()
            content = response_output_text(raw)
            if not content:
                raise RuntimeError("OpenAI Responses response has no output_text")
            return {
                "model": raw.get("model") or payload.get("model"),
                "provider_response_shape": "openai_responses",
                "provider_raw_response": raw,
                "usage": raw.get("usage"),
                "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": raw.get("status")}],
            }

        text_parts: list[str] = []
        completed_response: dict[str, Any] = {}
        event_count = 0
        stream_warning = None
        try:
            for line in response.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data:"):
                    continue
                data = line[len("data:") :].strip()
                if data == "[DONE]":
                    break
                try:
                    event = json.loads(data)
                except json.JSONDecodeError:
                    continue
                event_count += 1
                if event.get("type") == "response.output_text.delta":
                    text_parts.append(str(event.get("delta", "")))
                elif event.get("type") in {"response.completed", "response.incomplete"}:
                    completed_response = event.get("response") if isinstance(event.get("response"), dict) else {}
        except (requests.exceptions.ChunkedEncodingError, requests.exceptions.ConnectionError) as exc:
            stream_warning = f"{type(exc).__name__}: {exc}"
        content = "".join(text_parts).strip() or response_output_text(completed_response)
        if not content:
            if stream_warning:
                raise RuntimeError(stream_warning)
            raise RuntimeError(f"OpenAI Responses stream ended without output_text; events={event_count}")
        result = {
            "model": completed_response.get("model") or payload.get("model"),
            "stream": True,
            "provider_response_shape": "openai_responses",
            "provider_raw_response": completed_response,
            "usage": completed_response.get("usage"),
            "stream_event_count": event_count,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": completed_response.get("status")}],
        }
        if stream_warning:
            result["stream_transport_warning"] = stream_warning
        return result
    finally:
        session.close()


def build_gemini_generate_content_payload(
    payload: dict[str, Any],
    response_mime_type: str | None = "application/json",
    thinking_level: str | None = None,
    thinking_budget: int | None = None,
) -> dict[str, Any]:
    messages = payload.get("messages") if isinstance(payload.get("messages"), list) else []
    system_parts: list[str] = []
    user_parts: list[str] = []
    for message in messages:
        if not isinstance(message, dict):
            continue
        role = str(message.get("role", "user")).strip().lower()
        content = str(message.get("content", "")).strip()
        if not content:
            continue
        if role == "system":
            system_parts.append(content)
        else:
            user_parts.append(content)

    request_payload: dict[str, Any] = {
        "contents": [
            {
                "role": "user",
                "parts": [{"text": "\n\n".join(user_parts) if user_parts else ""}],
            }
        ],
        "generationConfig": {},
    }
    if response_mime_type:
        request_payload["generationConfig"]["responseMimeType"] = response_mime_type
    if system_parts:
        request_payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
    if payload.get("temperature") is not None:
        request_payload["generationConfig"]["temperature"] = payload["temperature"]
    if payload.get("top_p") is not None:
        request_payload["generationConfig"]["topP"] = payload["top_p"]
    if payload.get("max_tokens") is not None:
        request_payload["generationConfig"]["maxOutputTokens"] = payload["max_tokens"]
    thinking_config: dict[str, Any] = {}
    if thinking_level:
        thinking_config["thinkingLevel"] = thinking_level
    if thinking_budget is not None:
        thinking_config["thinkingBudget"] = thinking_budget
    if thinking_config:
        request_payload["generationConfig"]["thinkingConfig"] = thinking_config
    return request_payload


def gemini_response_text_and_finish(response: dict[str, Any]) -> tuple[str, Any]:
    candidates = response.get("candidates") if isinstance(response.get("candidates"), list) else []
    if not candidates:
        raise RuntimeError("Gemini response has no candidates")
    first = candidates[0] if isinstance(candidates[0], dict) else {}
    content = first.get("content") if isinstance(first.get("content"), dict) else {}
    parts = content.get("parts") if isinstance(content.get("parts"), list) else []
    text_parts = [str(part.get("text", "")) for part in parts if isinstance(part, dict) and part.get("text")]
    text = "".join(text_parts).strip()
    if not text:
        finish_reason = first.get("finishReason")
        prompt_feedback = response.get("promptFeedback")
        sample = json.dumps(first, ensure_ascii=False)[:1200]
        raise RuntimeError(
            "Gemini response candidate has no text content; "
            f"finishReason={finish_reason}; promptFeedback={prompt_feedback}; candidate_sample={sample}"
        )
    return text, first.get("finishReason")


def normalize_gemini_response(response: dict[str, Any], model: str) -> dict[str, Any]:
    text, finish_reason = gemini_response_text_and_finish(response)
    if finish_reason == "MAX_TOKENS":
        raise RuntimeError(
            "Gemini response stopped at MAX_TOKENS before a complete JSON answer. "
            "Increase max_tokens for this route or reduce prompt/batch size."
        )
    return {
        "model": model,
        "provider_response_shape": "gemini_generate_content",
        "provider_raw_response": response,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": text},
                "finish_reason": finish_reason,
            }
        ],
    }


def gemini_auth_headers(api_key: str, accept: str = "application/json") -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "Accept": accept,
        "x-goog-api-key": api_key,
    }


def gemini_query_params(api_key: str, send_key_query: bool) -> dict[str, str] | None:
    if not send_key_query:
        return None
    return {"key": api_key}


def post_gemini_generate_content(
    payload: dict[str, Any],
    api_key: str,
    config: dict[str, Any],
    timeout_sec: int,
) -> dict[str, Any]:
    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("The requests package is required for API calls in this runner.") from exc

    request_payload = build_gemini_generate_content_payload(
        payload,
        config.get("gemini_response_mime_type"),
        config.get("gemini_thinking_level"),
        config.get("gemini_thinking_budget"),
    )
    with requests.Session() as session:
        session.trust_env = not bool(config.get("ignore_environment_proxy"))
        response = session.post(
            config["url"],
            params=gemini_query_params(api_key, bool(config.get("gemini_send_key_query"))),
            json=request_payload,
            headers=gemini_auth_headers(api_key),
            timeout=timeout_sec,
        )
    text = response.text
    if not text.strip():
        raise RuntimeError(f"empty response body from Gemini API; HTTP status={response.status_code}")
    if response.status_code >= 400:
        raise RuntimeError(f"HTTP {response.status_code}: {text}")
    try:
        raw = response.json()
    except ValueError as exc:
        preview = text[:500].replace("\n", " ")
        raise RuntimeError(f"Gemini API response is not valid JSON: {preview}") from exc
    return normalize_gemini_response(raw, str(payload.get("model", "")))


def iter_sse_json_events(response: Any) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    data_lines: list[str] = []

    def flush_event() -> None:
        if not data_lines:
            return
        data = "\n".join(data_lines).strip()
        data_lines.clear()
        if not data or data == "[DONE]":
            return
        events.append(json.loads(data))

    for line in response.iter_lines(decode_unicode=True):
        if line is None:
            continue
        line = line.strip()
        if not line:
            flush_event()
            continue
        if line.startswith(":") or line.startswith("event:"):
            continue
        if line.startswith("data:"):
            data = line[len("data:") :].strip()
            if data == "[DONE]":
                break
            data_lines.append(data)
    flush_event()
    return events


def post_gemini_stream_generate_content(
    payload: dict[str, Any],
    api_key: str,
    config: dict[str, Any],
    timeout_sec: int,
) -> dict[str, Any]:
    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("The requests package is required for API calls in this runner.") from exc

    request_payload = build_gemini_generate_content_payload(
        payload,
        config.get("gemini_response_mime_type"),
        config.get("gemini_thinking_level"),
        config.get("gemini_thinking_budget"),
    )
    session = requests.Session()
    session.trust_env = not bool(config.get("ignore_environment_proxy"))
    response = session.post(
        config["url"],
        params=gemini_query_params(api_key, bool(config.get("gemini_send_key_query"))),
        json=request_payload,
        headers=gemini_auth_headers(api_key, accept="text/event-stream"),
        timeout=timeout_sec,
        stream=True,
    )
    if response.status_code >= 400:
        session.close()
        raise RuntimeError(f"HTTP {response.status_code}: {response.text}")

    content_parts: list[str] = []
    finish_reason = None
    event_samples: list[dict[str, Any]] = []
    events = iter_sse_json_events(response)
    for event in events:
        if len(event_samples) < 5:
            event_samples.append(event)
        try:
            text, event_finish_reason = gemini_response_text_and_finish(event)
        except RuntimeError:
            continue
        content_parts.append(text)
        if event_finish_reason:
            finish_reason = event_finish_reason

    content = "".join(content_parts).strip()
    session.close()
    if not content:
        sample = json.dumps(event_samples, ensure_ascii=False)[:1200]
        raise RuntimeError(f"Gemini stream ended without text; chunks={len(events)}; sample_events={sample}")
    return {
        "model": payload.get("model"),
        "stream": True,
        "provider_response_shape": "gemini_stream_generate_content",
        "stream_chunk_count": len(events),
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": finish_reason,
            }
        ],
    }


def build_anthropic_messages_payload(
    payload: dict[str, Any],
    stream: bool,
    preserve_fields: list[str] | None = None,
    content_blocks: bool = False,
) -> dict[str, Any]:
    messages = payload.get("messages") if isinstance(payload.get("messages"), list) else []
    system_parts: list[str] = []
    anthropic_messages: list[dict[str, Any]] = []
    for message in messages:
        if not isinstance(message, dict):
            continue
        role = str(message.get("role", "user")).strip().lower()
        content = str(message.get("content", "")).strip()
        if not content:
            continue
        if role == "system":
            system_parts.append(content)
            continue
        anthropic_role = "assistant" if role == "assistant" else "user"
        if content_blocks:
            anthropic_content: str | list[dict[str, str]] = [{"type": "text", "text": content}]
        else:
            anthropic_content = content
        anthropic_messages.append({"role": anthropic_role, "content": anthropic_content})

    request_payload: dict[str, Any] = {
        "model": payload.get("model"),
        "max_tokens": int(payload.get("max_tokens") or 4096),
        "messages": anthropic_messages,
    }
    if system_parts:
        request_payload["system"] = "\n\n".join(system_parts)
    if payload.get("temperature") is not None:
        request_payload["temperature"] = payload["temperature"]
    if payload.get("top_p") is not None:
        request_payload["top_p"] = payload["top_p"]
    for field in preserve_fields or []:
        if field in payload:
            request_payload[field] = payload[field]
    if stream:
        request_payload["stream"] = True
    return request_payload


def anthropic_messages_headers(
    api_key: str,
    anthropic_version: str,
    user_agent: str | None = None,
    auth_style: str | None = None,
    send_version: bool = True,
) -> dict[str, str]:
    auth_style = (auth_style or "both").strip().lower()
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if send_version:
        headers["anthropic-version"] = anthropic_version
    if auth_style in {"authorization", "bearer", "both"}:
        headers["Authorization"] = f"Bearer {api_key}"
    if auth_style in {"x-api-key", "x_api_key", "both"}:
        headers["x-api-key"] = api_key
    if "Authorization" not in headers and "x-api-key" not in headers:
        raise ValueError(f"unsupported Anthropic auth style: {auth_style}")
    if user_agent:
        headers["User-Agent"] = user_agent
    return headers


def normalize_anthropic_response(response: dict[str, Any], model: str) -> dict[str, Any]:
    content = response.get("content") if isinstance(response.get("content"), list) else []
    text_parts = [str(part.get("text", "")) for part in content if isinstance(part, dict) and part.get("text")]
    text = "".join(text_parts).strip()
    if not text:
        raise RuntimeError("Anthropic Messages response has no text content")
    return {
        "model": model,
        "provider_response_shape": "anthropic_messages",
        "provider_raw_response": response,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": text},
                "finish_reason": response.get("stop_reason"),
            }
        ],
    }


def post_anthropic_messages(
    payload: dict[str, Any],
    api_key: str,
    config: dict[str, Any],
    timeout_sec: int,
    stream: bool,
) -> dict[str, Any]:
    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("The requests package is required for API calls in this runner.") from exc

    request_payload = build_anthropic_messages_payload(
        payload,
        stream,
        config.get("preserve_request_fields"),
        bool(config.get("anthropic_content_blocks")),
    )
    response = requests.post(
        config["url"],
        json=request_payload,
        headers=anthropic_messages_headers(
            api_key,
            str(config.get("anthropic_version") or DEFAULT_ANTHROPIC_VERSION),
            config.get("user_agent"),
            config.get("anthropic_auth_style"),
            bool(True if config.get("anthropic_send_version") is None else config.get("anthropic_send_version")),
        ),
        timeout=timeout_sec,
        stream=stream,
    )
    if stream:
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text}")
        content_parts: list[str] = []
        reasoning_parts: list[str] = []
        finish_reason = None
        chunk_count = 0
        event_samples: list[dict[str, Any]] = []
        for line in response.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data:"):
                continue
            data = line[len("data:") :].strip()
            if data == "[DONE]":
                break
            chunk_count += 1
            try:
                event = json.loads(data)
            except json.JSONDecodeError:
                continue
            if len(event_samples) < 5:
                event_samples.append(sanitize_stream_event_for_error(event))
            parts, event_finish_reason = extract_stream_text_parts(event)
            reasoning_parts.extend(extract_stream_reasoning_parts(event))
            content_parts.extend(parts)
            if event_finish_reason:
                finish_reason = event_finish_reason

        content_text = "".join(content_parts).strip()
        if not content_text:
            sample = json.dumps(event_samples, ensure_ascii=False)[:1200]
            reasoning_chars = len("".join(reasoning_parts))
            reasoning_note = (
                "; stream returned reasoning_content but no assistant text. "
                "Confirm thinking/reasoning is disabled for this model route"
                if reasoning_chars
                else ""
            )
            raise RuntimeError(
                "Anthropic stream ended without text; "
                f"chunks={chunk_count}; reasoning_chars={reasoning_chars}{reasoning_note}; "
                f"sample_events={sample}"
            )
        return {
            "model": payload.get("model"),
            "stream": True,
            "provider_response_shape": "anthropic_messages",
            "stream_chunk_count": chunk_count,
            "stream_reasoning_chars": len("".join(reasoning_parts)),
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content_text},
                    "finish_reason": finish_reason,
                }
            ],
        }

    text = response.text
    if not text.strip():
        raise RuntimeError(f"empty response body from Anthropic Messages API; HTTP status={response.status_code}")
    if response.status_code >= 400:
        raise RuntimeError(f"HTTP {response.status_code}: {text}")
    try:
        raw = response.json()
    except ValueError as exc:
        preview = text[:500].replace("\n", " ")
        raise RuntimeError(f"Anthropic Messages API response is not valid JSON: {preview}") from exc
    return normalize_anthropic_response(raw, str(payload.get("model", "")))


def payload_for_route(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    routed = dict(payload)
    if config.get("model_id"):
        routed["model"] = config["model_id"]
    for field in config.get("omit_request_fields") or []:
        routed.pop(field, None)
    return routed


def post_model_request(
    payload: dict[str, Any],
    api_key: str,
    config: dict[str, Any],
    timeout_sec: int,
    stream: bool,
) -> dict[str, Any]:
    payload = payload_for_route(payload, config)
    api_shape = config["api_shape"]
    if api_shape == "gemini_generate_content":
        return post_gemini_generate_content(payload, api_key, config, timeout_sec)
    if api_shape == "gemini_stream_generate_content":
        return post_gemini_stream_generate_content(payload, api_key, config, timeout_sec)
    if api_shape == "openai_chat_completions":
        return post_chat_completion(payload, api_key, config, timeout_sec, stream)
    if api_shape == "openai_responses":
        return post_openai_responses(payload, api_key, config, timeout_sec, stream)
    if api_shape == "anthropic_messages":
        return post_anthropic_messages(payload, api_key, config, timeout_sec, stream)
    raise ValueError(f"unsupported api_shape: {api_shape}")


def strip_json_markdown_fence(text: str) -> str:
    stripped = text.strip()
    for prefix in ("\ufeff", "\u200b", "\u00e2\u0080\u008b", "\u00ef\u00bb\u00bf"):
        while stripped.startswith(prefix):
            stripped = stripped[len(prefix) :].lstrip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if not lines:
        return stripped
    if lines[0].strip().startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def extract_content_json(response: dict[str, Any]) -> dict[str, Any] | None:
    try:
        content = response["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return None
    if not isinstance(content, str) or not content.strip():
        return None
    cleaned = strip_json_markdown_fence(content)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as direct_error:
        decoder = json.JSONDecoder()
        matches: list[dict[str, Any]] = []
        required_keys = {"prompt_version", "target", "selection_mode", "candidates"}
        for match in re.finditer(r"\{", cleaned):
            try:
                candidate, _ = decoder.raw_decode(cleaned, match.start())
            except json.JSONDecodeError:
                continue
            if isinstance(candidate, dict) and required_keys.issubset(candidate):
                matches.append(candidate)
        if not matches:
            raise direct_error
        return matches[-1]
    return parsed


def make_output_stem(request_path: Path, repeat_index: int) -> str:
    return stable_output_stem(request_path, repeat_index)


def stable_output_stem(request_path: Path, repeat_index: int) -> str:
    stem = request_path.name.replace(".request.json", "")
    return f"{stem}_rep{repeat_index}"


def output_dirs_for_request(args: argparse.Namespace, payload: dict[str, Any], request_path: Path) -> tuple[Path, Path]:
    if not args.group_output_by_model:
        return args.report_dir, args.validation_dir
    tag = model_tag_from_payload(payload, request_path)
    return args.report_dir / tag, args.validation_dir / tag


def success_manifest_path(report_dir: Path, request_path: Path, repeat_index: int) -> Path:
    return report_dir / f"{stable_output_stem(request_path, repeat_index)}.success.json"


def request_attempt_exists(report_dir: Path, request_path: Path, repeat_index: int) -> bool:
    stem = stable_output_stem(request_path, repeat_index)
    suffixes = (".raw_response.json", ".selection.json", ".error.txt", ".success.json")
    return any(filesystem_path(report_dir / f"{stem}{suffix}").is_file() for suffix in suffixes)


def portable_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(resolved)


def resolve_manifest_path(value: Any, manifest_path: Path) -> Path | None:
    if not isinstance(value, str) or not value.strip():
        return None
    path = Path(value)
    if path.is_absolute():
        return path
    repo_path = ROOT / path
    if filesystem_path(repo_path).exists():
        return repo_path
    return manifest_path.parent / path


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with filesystem_path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def api_config_sha256(config: dict[str, Any], stream: bool) -> str:
    record = json.dumps({"config": config, "stream": stream}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(record.encode("utf-8")).hexdigest()


def success_manifest_is_valid(
    path: Path, *, allow_skipped: bool = False, config_hash: str | None = None
) -> bool:
    try:
        data = json.loads(filesystem_path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return False
    if not isinstance(data, dict):
        return False
    if data.get("ok") is not True:
        return False
    if config_hash is not None and data.get("api_config_sha256") != config_hash:
        return False
    validation_status = str(data.get("validation_status", "")).strip().lower()
    allowed_statuses = {"passed", "skipped"} if allow_skipped else {"passed"}
    if validation_status not in allowed_statuses:
        return False
    artifact_keys = {
        "request": "request_path",
        "selection": "selection_path",
        "raw_response": "raw_response_path",
    }
    resolved: dict[str, Path] = {}
    for artifact_name, key in artifact_keys.items():
        artifact_path = resolve_manifest_path(data.get(key), path)
        if artifact_path is None or not filesystem_path(artifact_path).is_file():
            return False
        resolved[artifact_name] = artifact_path

    hashes = data.get("sha256") if isinstance(data.get("sha256"), dict) else {}
    for artifact_name, artifact_path in resolved.items():
        expected = hashes.get(artifact_name)
        if expected and file_sha256(artifact_path) != expected:
            return False

    if allow_skipped:
        return True

    validation_path = resolve_manifest_path(data.get("validation_path"), path)
    if validation_path is None:
        validation_dir = resolve_manifest_path(data.get("validation_dir"), path)
        if validation_dir is None:
            return False
        validation_path = validation_dir / f"{resolved['selection'].stem}.validation.json"
    if not filesystem_path(validation_path).is_file():
        return False
    try:
        validation = json.loads(filesystem_path(validation_path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return False
    if validation.get("valid") is not True or int(validation.get("error_count", 0) or 0) != 0:
        return False
    expected_validation_hash = hashes.get("validation")
    return not expected_validation_hash or file_sha256(validation_path) == expected_validation_hash


def stale_success_manifest_exists(path: Path, *, config_hash: str | None = None) -> bool:
    return filesystem_path(path).is_file() and not success_manifest_is_valid(path, config_hash=config_hash)


def write_success_manifest(
    path: Path,
    request_path: Path,
    repeat_index: int,
    tag: str,
    selection_path: Path,
    raw_path: Path,
    validation_dir: Path,
    validation_status: str,
    *,
    config_hash: str | None = None,
) -> None:
    validation_path = validation_dir / f"{selection_path.stem}.validation.json"
    artifacts = {
        "request": request_path,
        "selection": selection_path,
        "raw_response": raw_path,
    }
    if filesystem_path(validation_path).is_file():
        artifacts["validation"] = validation_path
    data = {
        "ok": True,
        "request_name": request_path.name,
        "request_path": portable_path(request_path),
        "repeat_index": repeat_index,
        "model_tag": tag,
        "selection_path": portable_path(selection_path),
        "raw_response_path": portable_path(raw_path),
        "validation_dir": portable_path(validation_dir),
        "validation_path": portable_path(validation_path) if "validation" in artifacts else None,
        "validation_status": validation_status,
        "sha256": {
            name: file_sha256(artifact_path)
            for name, artifact_path in artifacts.items()
            if filesystem_path(artifact_path).is_file()
        },
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    if config_hash is not None:
        data["api_config_sha256"] = config_hash
    write_json_safely(path, data)


def resolve_batch_path(request_path: Path, payload: dict[str, Any], fallback_batch: Path) -> Path:
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    metadata_batch = metadata.get("candidate_batch_jsonl")
    if metadata_batch:
        path = Path(str(metadata_batch))
        if not path.is_absolute():
            path = ROOT / path
        if filesystem_path(path).exists():
            return path

    request_stem = request_path.name.replace(".request.json", "")
    match = re.match(r"^(?P<batch>.+)_t\d+p?\d*$", request_stem)
    if match:
        inferred = DEFAULT_BATCH_DIR / f"{match.group('batch')}.jsonl"
        if filesystem_path(inferred).exists():
            return inferred

    return fallback_batch


def run_validation(
    selection_path: Path,
    batch_path: Path,
    report_dir: Path,
    validator_script: Path,
    min_candidates: int,
    max_candidates: int,
    target_id: str,
) -> int:
    import subprocess
    import sys

    command = [
        sys.executable,
        str(validator_script),
        str(selection_path),
        "--candidate-batch-jsonl",
        str(batch_path),
        "--report-dir",
        str(report_dir),
        "--min-candidates",
        str(min_candidates),
        "--max-candidates",
        str(max_candidates),
        "--target-id",
        target_id,
    ]
    completed = subprocess.run(command, cwd=ROOT)
    return completed.returncode


def mkdir_safely(path: Path) -> None:
    filesystem_path(path).mkdir(parents=True, exist_ok=True)


def write_text_safely(path: Path, text: str) -> None:
    mkdir_safely(path.parent)
    target = filesystem_path(path)
    temporary = target.with_name(
        f".{target.name}.{os.getpid()}.{threading.get_ident()}.tmp"
    )
    try:
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, target)
    finally:
        if temporary.exists():
            temporary.unlink()


def write_json_safely(path: Path, data: Any) -> None:
    write_text_safely(path, json.dumps(data, indent=2, ensure_ascii=False))


def classify_provider_error(message: str) -> str:
    lower = str(message).lower()
    if re.search(r"\bhttp\s+(401|403)\b", lower) or any(
        term in lower for term in ("invalid api key", "authentication failed", "unauthorized")
    ):
        return "authentication"
    if re.search(r"\bhttp\s+402\b", lower) or any(
        term in lower
        for term in (
            "insufficient balance", "insufficient_balance", "insufficient quota",
            "insufficient_quota", "quota exceeded", "payment required",
            "arrearage", "overdue-payment", "account is in good standing",
            "billing", "credit exhausted", "credits exhausted",
            # Chinese provider error strings for insufficient balance and overdue payment.
            "\u4f59\u989d\u4e0d\u8db3", "\u6b20\u8d39",
        )
    ):
        return "billing_or_quota"
    if re.search(r"\bhttp\s+429\b", lower) or "rate limit" in lower:
        return "rate_limit"
    if re.search(r"\bhttp\s+5\d\d\b", lower):
        return "provider_server_error"
    if "timeout" in lower or "timed out" in lower:
        return "timeout"
    if any(
        term in lower
        for term in (
            "sslerror", "ssleoferror", "unexpected_eof_while_reading",
            "connection reset", "connection aborted", "remote end closed connection",
            "response ended prematurely", "chunkedencodingerror",
        )
    ):
        return "transport_error"
    return "other"


def new_provider_abort_state() -> tuple[threading.Event, threading.Lock, list[str | None]]:
    return threading.Event(), threading.Lock(), [None]


def trip_provider_abort(
    state: tuple[threading.Event, threading.Lock, list[str | None]], reason: str
) -> None:
    event, lock, reason_holder = state
    with lock:
        if not event.is_set():
            reason_holder[0] = reason
            event.set()


def provider_abort_reason(
    state: tuple[threading.Event, threading.Lock, list[str | None]] | None,
) -> str | None:
    if state is None:
        return None
    event, lock, reason_holder = state
    if not event.is_set():
        return None
    with lock:
        return reason_holder[0] or "fatal provider error"


def wait_for_launch_slot(delay_sec: float, lock: threading.Lock, next_launch_time: list[float]) -> None:
    """Space request launches across workers without serializing API waits."""
    if delay_sec <= 0:
        return
    with lock:
        now = time.monotonic()
        wait_sec = max(0.0, next_launch_time[0] - now)
        next_launch_time[0] = max(now, next_launch_time[0]) + delay_sec
    if wait_sec > 0:
        time.sleep(wait_sec)


def format_duration(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        return "--:--"
    total = int(round(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours:d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def progress_line(done: int, total: int, failures: int, started_at: float, width: int = 24) -> str:
    if total <= 0:
        total = 1
    done = min(max(done, 0), total)
    elapsed = max(0.0, time.monotonic() - started_at)
    fraction = done / total
    filled = min(width, int(round(width * fraction)))
    bar = "#" * filled + "-" * (width - filled)
    remaining = total - done
    eta = None
    if done > 0 and remaining > 0 and elapsed > 0:
        eta = elapsed * remaining / done
    elif remaining == 0:
        eta = 0.0
    return (
        f"[{bar}] {done}/{total} done | failed {failures} | "
        f"elapsed {format_duration(elapsed)} | eta {format_duration(eta)}"
    )


def truncate_one_line(text: str, max_chars: int = 300) -> str:
    text = " ".join(str(text).split())
    if len(text) <= max_chars:
        return text
    if max_chars <= 3:
        return "." * max_chars
    return text[: max_chars - 3] + "..."


def format_failure_summary(details: list[str], max_items: int = 10, max_chars: int = 300) -> str:
    cleaned = [truncate_one_line(detail, max_chars=max_chars) for detail in details if detail]
    if not cleaned:
        return ""
    lines = ["Failure summary:"]
    for index, detail in enumerate(cleaned[:max_items], start=1):
        lines.append(f"  {index}. {detail}")
    remaining = len(cleaned) - max_items
    if remaining > 0:
        lines.append(f"  ... {remaining} more failure(s).")
    return "\n".join(lines)


def format_group_progress(
    completed_by_tag: dict[str, int],
    failures_by_tag: dict[str, int],
    totals_by_tag: dict[str, int],
    started_at: float,
) -> str:
    lines = ["Progress by model:"]
    for tag in totals_by_tag:
        lines.append(
            f"  {tag:<8} "
            + progress_line(
                completed_by_tag.get(tag, 0),
                totals_by_tag[tag],
                failures_by_tag.get(tag, 0),
                started_at,
                width=16,
            )
        )
    return "\n".join(lines)


def run_one_request(
    request_path: Path,
    repeat_index: int,
    args: argparse.Namespace,
    print_lock: threading.Lock,
    global_launch_state: tuple[threading.Lock, list[float]],
    launch_states_by_tag: dict[str, tuple[threading.Lock, list[float]]],
    worker_semaphores_by_tag: dict[str, threading.Semaphore],
    abort_states_by_tag: dict[
        str, tuple[threading.Event, threading.Lock, list[str | None]]
    ] | None = None,
) -> tuple[int, str | None, str]:
    payload = load_json(request_path)
    tag = model_tag_from_payload(payload, request_path)
    config = api_config_from_payload(payload, args)
    report_dir, validation_dir = output_dirs_for_request(args, payload, request_path)
    mkdir_safely(report_dir)
    mkdir_safely(validation_dir)
    success_path = success_manifest_path(report_dir, request_path, repeat_index)
    stream = args.stream if config.get("stream") is None else bool(config["stream"])
    config_hash = api_config_sha256(config, stream) if getattr(args, "routes", None) is not None else None
    if not getattr(args, "rerun_successful", False) and success_manifest_is_valid(success_path, config_hash=config_hash):
        with print_lock:
            print(f"Skipping [{tag}] {request_path.name} repeat {repeat_index}/{args.repeats}; success={success_path}")
        return 0, None, tag
    if not getattr(args, "rerun_successful", False) and stale_success_manifest_exists(success_path, config_hash=config_hash):
        return (
            1,
            f"{request_path.name}: refusing to overwrite stale or invalid success manifest: {success_path}",
            tag,
        )
    if getattr(args, "skip_attempted", False) and request_attempt_exists(report_dir, request_path, repeat_index):
        with print_lock:
            print(f"Skipping [{tag}] {request_path.name} repeat {repeat_index}/{args.repeats}; prior attempt retained")
        return 0, None, tag
    abort_state = abort_states_by_tag.get(tag) if abort_states_by_tag else None
    abort_reason = provider_abort_reason(abort_state)
    if abort_reason:
        return 1, f"{request_path.name}: skipped after fatal {tag} provider error: {abort_reason}", tag
    output_stem = make_output_stem(request_path, repeat_index)
    raw_path = report_dir / f"{output_stem}.raw_response.json"
    selection_path = report_dir / f"{output_stem}.selection.json"
    error_path = report_dir / f"{output_stem}.error.txt"
    try:
        api_key_env, api_key = resolve_api_key_from_env(config)
    except RuntimeError as exc:
        write_text_safely(error_path, str(exc))
        return 1, f"{request_path.name}: error={error_path}; message={exc}", tag

    semaphore = worker_semaphores_by_tag.get(tag)
    acquired_semaphore = False

    try:
        if semaphore is not None:
            semaphore.acquire()
            acquired_semaphore = True
        abort_reason = provider_abort_reason(abort_state)
        if abort_reason:
            return 1, f"{request_path.name}: skipped after fatal {tag} provider error: {abort_reason}", tag
        with print_lock:
            print(f"Calling [{tag}] {request_path.name} repeat {repeat_index}/{args.repeats} key={api_key_env}")
        if args.delay_scope == "model":
            launch_lock, next_launch_time = launch_states_by_tag.setdefault(tag, (threading.Lock(), [0.0]))
        else:
            launch_lock, next_launch_time = global_launch_state
        wait_for_launch_slot(args.delay_sec, launch_lock, next_launch_time)
        response = post_model_request(payload, api_key, config, args.timeout_sec, stream)
        write_json_safely(raw_path, response)
        selection = extract_content_json(response)
        if selection is None:
            with print_lock:
                print(f"  saved raw response, but no parseable JSON content: {raw_path}")
            return 1, f"{request_path.name}: no parseable JSON content; raw={raw_path}", tag

        write_json_safely(selection_path, selection)
        with print_lock:
            print(f"  saved selection: {selection_path}")
        if args.skip_validation:
            write_success_manifest(
                success_path,
                request_path,
                repeat_index,
                tag,
                selection_path,
                raw_path,
                validation_dir,
                "skipped",
            )
            return 0, None, tag
        mkdir_safely(validation_dir)
        validation_code = run_validation(
            selection_path,
            resolve_batch_path(request_path, payload, args.candidate_batch_jsonl),
            validation_dir,
            args.validator_script,
            args.min_candidates,
            args.max_candidates,
            args.target_id,
        )
        if validation_code and args.allow_validation_failures:
            with print_lock:
                print(f"  validation failed, keeping output for audit and continuing: {selection_path}")
            return 0, None, tag
        if validation_code:
            return validation_code, f"{request_path.name}: validation failed; selection={selection_path}", tag
        write_success_manifest(
            success_path,
            request_path,
            repeat_index,
            tag,
            selection_path,
            raw_path,
            validation_dir,
            "passed",
            config_hash=config_hash,
        )
        return 0, None, tag
    except Exception as exc:  # noqa: BLE001 - batch runner should keep going.
        classification = classify_provider_error(str(exc))
        write_text_safely(error_path, f"classification={classification}\n{exc}")
        if classification in {"authentication", "billing_or_quota"} and abort_state is not None:
            trip_provider_abort(abort_state, f"{classification}: {truncate_one_line(str(exc), 180)}")
        with print_lock:
            print(f"  error saved: {error_path}")
        return 1, f"{request_path.name}: error={error_path}; class={classification}; message={exc}", tag
    finally:
        if acquired_semaphore and semaphore is not None:
            semaphore.release()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request-json", nargs="*", default=None, help="One or more prepared request JSON files.")
    parser.add_argument("--request-list", type=Path, default=None, help="Text file with one prepared request JSON path per line.")
    parser.add_argument("--request-dir", type=Path, default=DEFAULT_REQUEST_DIR)
    parser.add_argument(
        "--request-glob",
        default="li50_t*.request.json",
    )
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT_DIR)
    parser.add_argument("--validation-dir", type=Path, default=DEFAULT_VALIDATION_DIR)
    parser.add_argument("--candidate-batch-jsonl", type=Path, default=DEFAULT_BATCH)
    parser.add_argument("--routes-json", type=Path, help="Local endpoint and credential environment variable configuration by model tag.")
    parser.add_argument("--api-key-env", default="")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    parser.add_argument("--api-shape", default=DEFAULT_API_SHAPE)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--delay-sec", type=float, default=2.0)
    parser.add_argument("--timeout-sec", type=int, default=900)
    parser.add_argument("--workers", type=int, default=1, help="Global parallel API worker count when --workers-per-model is not set.")
    parser.add_argument(
        "--workers-per-model",
        type=int,
        default=0,
        help="When >0, allow this many concurrent requests per model tag and derive total workers from model count.",
    )
    parser.add_argument(
        "--delay-scope",
        choices=["global", "model"],
        default="global",
        help="Apply --delay-sec globally across all requests or independently within each model tag.",
    )
    parser.add_argument("--stream", dest="stream", action="store_true", default=True)
    parser.add_argument("--no-stream", dest="stream", action="store_false")
    parser.add_argument("--min-candidates", type=int, default=12)
    parser.add_argument("--max-candidates", type=int, default=20)
    parser.add_argument("--target-id", default="long_life_li_metal_battery_additive")
    parser.add_argument("--skip-validation", action="store_true")
    parser.add_argument(
        "--allow-validation-failures",
        action="store_true",
        help="Do not fail the whole sweep when a selection fails validation; downstream aggregation will skip invalid selections.",
    )
    parser.add_argument(
        "--allow-unverified-models",
        action="store_true",
        help="Allow API calls for payloads marked model_verified=false or placeholder model IDs.",
    )
    parser.add_argument(
        "--validator-script",
        type=Path,
        default=ROOT / "LLM_Virtual_Screening/scripts/validate_llm_selection.py",
        help="Validator script used for saved selections.",
    )
    parser.add_argument("--dry-run", action="store_true", help="List requests and API target without calling the model.")
    parser.add_argument("--list-limit", type=int, default=50, help="Maximum request paths to print in setup output.")
    parser.add_argument("--progress", dest="progress", action="store_true", default=True)
    parser.add_argument("--no-progress", dest="progress", action="store_false")
    parser.add_argument("--group-progress", action="store_true", help="Print one progress bar per model tag.")
    parser.add_argument("--group-output-by-model", action="store_true", help="Write outputs under report/validation subdirectories by model tag.")
    parser.add_argument("--rerun-successful", action="store_true", help="Re-run requests even if a success manifest already exists.")
    parser.add_argument(
        "--skip-attempted",
        action="store_true",
        help="First-pass resume: skip requests with any retained raw, selection, error, or success artifact.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    args.routes = load_routes(args.routes_json) if args.routes_json else None
    if args.workers < 1:
        raise ValueError("--workers must be at least 1")
    if args.workers_per_model < 0:
        raise ValueError("--workers-per-model cannot be negative")
    if args.repeats < 1:
        raise ValueError("--repeats must be at least 1")
    paths = interleave_request_paths(request_paths(args))
    if not args.dry_run:
        validate_payloads_safe_for_api(paths, args.allow_unverified_models)

    configs = collect_api_configs(paths, args)
    missing_configs = [] if args.dry_run else [config for config in configs if api_key_env_source(config) is None]
    if missing_configs and not args.dry_run:
        missing_envs = sorted({api_key_env_requirement(config) for config in missing_configs})
        example_envs = sorted({api_key_env_candidates(config)[0] for config in missing_configs})
        examples = "\n".join(f'  $env:{name} = "..."' for name in example_envs)
        raise SystemExit(f"Missing API key environment variable(s): {', '.join(missing_envs)}\nSet outside the repository, for example:\n{examples}")

    print("API targets:")
    for config in configs:
        key_source = None if args.dry_run else api_key_env_source(config)
        key_status = "unchecked" if args.dry_run else f"set via {key_source}" if key_source else "missing"
        alias_label = ""
        aliases = optional_string_list(config.get("api_key_env_aliases"))
        if aliases:
            alias_label = f" aliases=[{', '.join(aliases)}]"
        stream_label = "default" if config.get("stream") is None else str(config["stream"]).lower()
        print(
            f"  {config['tag']}: {config['api_shape']} "
            f"{config['api_key_env']}={key_status}{alias_label} stream={stream_label} {config['url']}"
        )
    print(f"Default streaming requested: {args.stream}")
    print(f"Rerun successful requests: {bool(args.rerun_successful)}")
    print(f"Workers: {args.workers}")
    if args.workers_per_model:
        print(f"Workers per model: {args.workers_per_model}")
    print(f"Launch delay: {args.delay_sec} sec")
    print(f"Delay scope: {args.delay_scope}")
    print(f"Request payloads: {len(paths)}")
    list_limit = max(0, args.list_limit)
    for path in paths[:list_limit]:
        print(f"  {path}")
    if len(paths) > list_limit:
        print(f"  ... {len(paths) - list_limit} more")
    jobs = [(request_path, repeat_index) for request_path in paths for repeat_index in range(1, args.repeats + 1)]
    totals_by_tag = Counter(model_tag_from_payload(load_json(request_path), request_path) for request_path, _ in jobs)
    abort_states_by_tag = {tag: new_provider_abort_state() for tag in totals_by_tag}
    max_workers = effective_worker_count(len(jobs), totals_by_tag, args.workers, args.workers_per_model)
    if args.workers_per_model:
        print(f"Effective total workers: {max_workers} ({args.workers_per_model} per model across {len(totals_by_tag)} model tags)")
    if args.dry_run:
        return

    mkdir_safely(args.report_dir)
    mkdir_safely(args.validation_dir)

    completed_by_tag: dict[str, int] = {tag: 0 for tag in totals_by_tag}
    failures_by_tag: dict[str, int] = {tag: 0 for tag in totals_by_tag}
    failures = 0
    completed = 0
    started_at = time.monotonic()
    print_lock = threading.Lock()
    global_launch_state = (threading.Lock(), [0.0])
    launch_states_by_tag: dict[str, tuple[threading.Lock, list[float]]] = {}
    worker_semaphores_by_tag = (
        {tag: threading.Semaphore(args.workers_per_model) for tag in totals_by_tag}
        if args.workers_per_model
        else {}
    )
    if args.progress:
        if args.group_progress:
            print(format_group_progress(completed_by_tag, failures_by_tag, totals_by_tag, started_at))
        else:
            print(progress_line(completed, len(jobs), failures, started_at))
    failure_details: list[str] = []
    if max_workers == 1:
        for request_path, repeat_index in jobs:
            result_code, failure_detail, tag = run_one_request(
                request_path,
                repeat_index,
                args,
                print_lock,
                global_launch_state,
                launch_states_by_tag,
                worker_semaphores_by_tag,
                abort_states_by_tag,
            )
            failures += result_code
            completed_by_tag[tag] = completed_by_tag.get(tag, 0) + 1
            failures_by_tag[tag] = failures_by_tag.get(tag, 0) + result_code
            if result_code and failure_detail:
                failure_details.append(failure_detail)
            completed += 1
            if args.progress:
                if args.group_progress:
                    print(format_group_progress(completed_by_tag, failures_by_tag, totals_by_tag, started_at))
                else:
                    print(progress_line(completed, len(jobs), failures, started_at))
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [
                executor.submit(
                    run_one_request,
                    request_path,
                    repeat_index,
                    args,
                    print_lock,
                    global_launch_state,
                    launch_states_by_tag,
                    worker_semaphores_by_tag,
                    abort_states_by_tag,
                )
                for request_path, repeat_index in jobs
            ]
            for future in as_completed(futures):
                result_code, failure_detail, tag = future.result()
                failures += result_code
                completed_by_tag[tag] = completed_by_tag.get(tag, 0) + 1
                failures_by_tag[tag] = failures_by_tag.get(tag, 0) + result_code
                if result_code and failure_detail:
                    failure_details.append(failure_detail)
                completed += 1
                if args.progress:
                    with print_lock:
                        if args.group_progress:
                            print(format_group_progress(completed_by_tag, failures_by_tag, totals_by_tag, started_at))
                        else:
                            print(progress_line(completed, len(jobs), failures, started_at))

    summary = format_failure_summary(failure_details)
    if summary:
        print(summary)
    if failures:
        raise SystemExit(f"{failures} request or validation step(s) failed")


if __name__ == "__main__":
    main()
