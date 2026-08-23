from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict

import requests


@dataclass
class LLMConfig:
    base_url: str
    model: str
    api_key_env: str
    temperature: float = 0.0
    max_tokens: int = 1200
    timeout_sec: int = 120
    enable_thinking: bool = False

    @property
    def api_key(self) -> str:
        key = os.environ.get(self.api_key_env, "").strip()
        if not key:
            raise RuntimeError(
                f"Missing API key env var '{self.api_key_env}'. "
                "Set it before running this script."
            )
        return key


def chat_completion(cfg: LLMConfig, system_prompt: str, user_prompt: str) -> str:
    url = cfg.base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {cfg.api_key}",
        "Content-Type": "application/json",
    }
    payload: Dict[str, Any] = {
        "model": cfg.model,
        "temperature": cfg.temperature,
        "max_tokens": cfg.max_tokens,
        "enable_thinking": cfg.enable_thinking,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    resp = requests.post(url, headers=headers, data=json.dumps(payload), timeout=cfg.timeout_sec)
    if resp.status_code >= 300:
        raise RuntimeError(f"LLM API error {resp.status_code}: {resp.text[:1000]}")
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def parse_json_from_text(text: str) -> Dict[str, Any]:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = text[start : end + 1]
        return json.loads(candidate)

    raise ValueError("Cannot parse JSON from LLM response.")
