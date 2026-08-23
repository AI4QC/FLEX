"""Build offline request payloads from one Prompt and candidate-card batch."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROMPT = ROOT / "LLM_Virtual_Screening/prompts/li_metal_additive_v006.jsonl"
DEFAULT_BATCH = ROOT / "LLM_Virtual_Screening/data/prompt_batches/li50.jsonl"
DEFAULT_OUTPUT_DIR = ROOT / "LLM_Virtual_Screening/data/prompt_payloads"


def load_prompt(path: Path, prompt_id: str | None) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(path)
    with path.open("r", encoding="utf-8-sig") as handle:
        prompts = [json.loads(line) for line in handle if line.strip()]
    if not prompts:
        raise ValueError(f"no prompt records found in {path}")
    if prompt_id is None:
        return prompts[0]
    for prompt in prompts:
        if prompt.get("prompt_id") == prompt_id:
            return prompt
    raise ValueError(f"prompt_id {prompt_id!r} not found in {path}")


def load_cards(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(path)
    with path.open("r", encoding="utf-8") as handle:
        cards = [json.loads(line) for line in handle if line.strip()]
    if not cards:
        raise ValueError(f"no candidate cards found in {path}")
    return cards


def build_candidate_block(cards: list[dict[str, Any]]) -> str:
    return json.dumps(
        {"candidate_card_count": len(cards), "candidate_cards": cards},
        ensure_ascii=False,
        indent=2,
    )


def make_payload(
    prompt: dict[str, Any], cards: list[dict[str, Any]], temperature: float | None
) -> dict[str, Any]:
    resolved_temperature = prompt.get("temperature", 1.0) if temperature is None else temperature
    user_content = (
        prompt["user"].rstrip()
        + "\n\nCandidate cards JSON follows. Select only from these cards and return only JSON.\n\n"
        + build_candidate_block(cards)
    )
    return {
        "model": prompt.get("model"),
        "temperature": resolved_temperature,
        "top_p": prompt.get("top_p", 1.0),
        "max_tokens": prompt.get("max_tokens", 4000),
        "response_format": prompt.get("response_format", {"type": "json_object"}),
        "thinking": prompt.get("thinking", {"type": "disabled"}),
        "messages": [
            {"role": "system", "content": prompt["system"]},
            {"role": "user", "content": user_content},
        ],
        "metadata": {
            "prompt_id": prompt.get("prompt_id"),
            "target_id": prompt.get("target_id"),
            "expected_output_schema": prompt.get("expected_output_schema"),
            "candidate_batch_jsonl": None,
            "candidate_card_count": len(cards),
            "temperature": resolved_temperature,
            "notes": prompt.get("notes"),
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt-jsonl", type=Path, default=DEFAULT_PROMPT)
    parser.add_argument("--prompt-id", default=None)
    parser.add_argument("--candidate-batch-jsonl", type=Path, default=DEFAULT_BATCH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--output-name", default=None)
    parser.add_argument("--temperatures", nargs="*", type=float, default=[0.5])
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    prompt = load_prompt(args.prompt_jsonl, args.prompt_id)
    cards = load_cards(args.candidate_batch_jsonl)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    batch_stem = args.candidate_batch_jsonl.stem
    written = []
    for temperature in args.temperatures:
        temp_label = str(temperature).replace(".", "p")
        output_name = args.output_name or f"{batch_stem}_t{temp_label}.request.json"
        if len(args.temperatures) > 1 and args.output_name:
            stem = Path(args.output_name).stem
            suffix = Path(args.output_name).suffix or ".json"
            output_name = f"{stem}_temp{temp_label}{suffix}"
        output_path = args.output_dir / output_name
        payload = make_payload(prompt, cards, temperature)
        payload["metadata"]["candidate_batch_jsonl"] = str(args.candidate_batch_jsonl)
        payload["metadata"]["candidate_batch_id"] = args.candidate_batch_jsonl.stem
        output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        written.append(str(output_path))
    print("Wrote prompt payloads:")
    for path in written:
        print(f"  {path}")


if __name__ == "__main__":
    main()
