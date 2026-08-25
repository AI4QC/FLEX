#!/usr/bin/env python3
"""Summarize retained LLM token usage and optionally calculate configured cost."""

from __future__ import annotations

import argparse
import csv
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Any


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


def first_number(mapping: dict[str, Any], keys: tuple[str, ...]) -> int:
    for key in keys:
        value = mapping.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return int(value)
    return 0


def usage_mapping(response: dict[str, Any]) -> dict[str, Any] | None:
    if isinstance(response.get("usage"), dict):
        return response["usage"]
    provider = response.get("provider_raw_response")
    if isinstance(provider, dict):
        if isinstance(provider.get("usage"), dict):
            return provider["usage"]
        if isinstance(provider.get("usageMetadata"), dict):
            return provider["usageMetadata"]
    return None


def normalize_usage(response: dict[str, Any]) -> dict[str, int] | None:
    usage = usage_mapping(response)
    if usage is None:
        return None
    prompt = first_number(usage, ("prompt_tokens", "input_tokens", "promptTokenCount"))
    completion = first_number(usage, ("completion_tokens", "output_tokens", "candidatesTokenCount"))
    total = first_number(usage, ("total_tokens", "totalTokenCount")) or prompt + completion
    prompt_details = usage.get("prompt_tokens_details") if isinstance(usage.get("prompt_tokens_details"), dict) else {}
    completion_details = usage.get("completion_tokens_details") if isinstance(usage.get("completion_tokens_details"), dict) else {}
    cached = first_number(usage, ("cache_read_input_tokens", "cachedContentTokenCount"))
    cached = cached or first_number(prompt_details, ("cached_tokens",))
    reasoning = first_number(usage, ("thoughtsTokenCount",))
    reasoning = reasoning or first_number(completion_details, ("reasoning_tokens",))
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": total,
        "cached_input_tokens": cached,
        "reasoning_tokens": reasoning,
    }


def load_pricing(path: Path | None) -> tuple[str | None, dict[str, dict[str, Any]]]:
    if path is None:
        return None, {}
    data = json.loads(path.read_text(encoding="utf-8"))
    models = data.get("models")
    if not isinstance(models, dict):
        raise ValueError("pricing JSON must contain an object field named models")
    return str(data.get("currency") or "").strip() or None, models


def model_price(prices: dict[str, dict[str, Any]], model: str) -> dict[str, Any] | None:
    value = prices.get(model) or prices.get("*")
    return value if isinstance(value, dict) else None


def calculate_cost(tokens: dict[str, int], price: dict[str, Any] | None) -> float | None:
    if price is None:
        return None
    input_rate = price.get("input_per_million")
    output_rate = price.get("output_per_million")
    if not isinstance(input_rate, (int, float)) or not isinstance(output_rate, (int, float)):
        return None
    cached = min(tokens["cached_input_tokens"], tokens["prompt_tokens"])
    uncached = tokens["prompt_tokens"] - cached
    cached_rate = price.get("cached_input_per_million")
    if not isinstance(cached_rate, (int, float)):
        cached_rate = input_rate
    return (
        uncached * float(input_rate)
        + cached * float(cached_rate)
        + tokens["completion_tokens"] * float(output_rate)
    ) / 1_000_000


def summarize(run_dirs: list[Path], prices: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, str], dict[str, Any]] = defaultdict(
        lambda: {
            "raw_responses": 0, "responses_with_usage": 0, "prompt_tokens": 0,
            "completion_tokens": 0, "total_tokens": 0, "cached_input_tokens": 0,
            "reasoning_tokens": 0,
        }
    )
    seen: set[Path] = set()
    for run_dir in run_dirs:
        for path in filesystem_path(run_dir).rglob("*.raw_response.json"):
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            try:
                response = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            model = str(response.get("model") or "unknown")
            provider_shape = str(response.get("provider_response_shape") or "openai_chat_completions")
            key = (run_dir.name, model, provider_shape)
            row = groups[key]
            row["raw_responses"] += 1
            normalized = normalize_usage(response)
            if normalized is None:
                continue
            row["responses_with_usage"] += 1
            for token_key, value in normalized.items():
                row[token_key] += value

    rows = []
    for (run_label, model, provider_shape), values in sorted(groups.items()):
        coverage = values["responses_with_usage"] / values["raw_responses"] if values["raw_responses"] else 0.0
        cost = calculate_cost(values, model_price(prices, model))
        rows.append(
            {
                "run_label": run_label,
                "model": model,
                "provider_shape": provider_shape,
                **values,
                "usage_coverage": round(coverage, 6),
                "known_cost": None if cost is None else round(cost, 8),
                "cost_complete": bool(cost is not None and coverage == 1.0),
            }
        )
    return rows


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, action="append", required=True)
    parser.add_argument("--pricing-json", type=Path, default=None)
    parser.add_argument("--output-json", type=Path, default=None)
    parser.add_argument("--output-csv", type=Path, default=None)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    currency, prices = load_pricing(args.pricing_json)
    rows = summarize(args.run_dir, prices)
    report = {
        "currency": currency,
        "pricing_source": str(args.pricing_json) if args.pricing_json else None,
        "missing_usage_is_zero": False,
        "rows": rows,
    }
    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.output_csv:
        args.output_csv.parent.mkdir(parents=True, exist_ok=True)
        fields = list(rows[0]) if rows else ["run_label", "model", "provider_shape"]
        with args.output_csv.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
