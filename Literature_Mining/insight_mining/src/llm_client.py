from __future__ import annotations

import json
import os
from collections.abc import Mapping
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
    enable_thinking: bool | None = None

    @classmethod
    def from_mapping(cls, config: Mapping[str, Any]) -> LLMConfig:
        """Read endpoint and model settings, with environment fallbacks."""
        return cls(
            base_url=str(config.get("base_url") or os.getenv("FLEX_LLM_BASE_URL", "")).strip(),
            model=str(config.get("model") or os.getenv("FLEX_LLM_MODEL", "")).strip(),
            api_key_env=str(config.get("api_key_env") or "FLEX_LLM_API_KEY"),
            temperature=float(config.get("temperature", 0.0)),
            max_tokens=int(config.get("max_tokens", 1200)),
            timeout_sec=int(config.get("timeout_sec", 120)),
            enable_thinking=config.get("enable_thinking"),
        )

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
    if not cfg.base_url:
        raise RuntimeError("Set llm.base_url or FLEX_LLM_BASE_URL to the chat API base URL.")
    if not cfg.model:
        raise RuntimeError("Set llm.model or FLEX_LLM_MODEL to the desired chat model name.")
    url = cfg.base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {cfg.api_key}",
        "Content-Type": "application/json",
    }
    payload: Dict[str, Any] = {
        "model": cfg.model,
        "temperature": cfg.temperature,
        "max_tokens": cfg.max_tokens,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if cfg.enable_thinking is not None:
        payload["enable_thinking"] = cfg.enable_thinking
    # These messages are persisted in scan records and logs. Keep diagnostics
    # without copying endpoint details or provider response bodies into them.
    try:
        resp = requests.post(url, headers=headers, data=json.dumps(payload), timeout=cfg.timeout_sec)
    except requests.exceptions.ReadTimeout:
        raise RuntimeError(f"LLM read timed out after {cfg.timeout_sec} seconds.") from None
    except requests.exceptions.Timeout:
        raise RuntimeError(f"LLM request timed out after {cfg.timeout_sec} seconds.") from None
    except requests.exceptions.RequestException as exc:
        raise RuntimeError(f"LLM request failed ({type(exc).__name__}).") from None
    if resp.status_code >= 300:
        raise RuntimeError(f"LLM API error {resp.status_code}.")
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
