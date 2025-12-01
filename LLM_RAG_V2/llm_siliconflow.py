import json
import logging
from typing import Any, Dict, List

from openai import OpenAI

from config import SILICONFLOW_BASE_URL, get_siliconflow_api_key, load_api_keys


logger = logging.getLogger(__name__)


def create_siliconflow_client() -> OpenAI:
    """
    Create an OpenAI-compatible client for the SiliconFlow endpoint.
    """
    api_keys = load_api_keys()
    api_key = get_siliconflow_api_key(api_keys)
    client = OpenAI(api_key=api_key, base_url=SILICONFLOW_BASE_URL)
    return client


def call_qwen_vl_for_text(
    client: OpenAI,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.1,
    max_tokens: int = 2048,
) -> str:
    """
    Call a Qwen-VL model in text-only mode and return the response content.
    """
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return resp.choices[0].message.content  # type: ignore[no-any-return]


def call_qwen_vl_for_image(
    client: OpenAI,
    model: str,
    system_prompt: str,
    image_url: str,
    temperature: float = 0.1,
    max_tokens: int = 2048,
) -> str:
    """
    Call a Qwen-VL model in multimodal (text + image) mode.

    The image URL format must follow SiliconFlow's documentation; this function
    only sketches the expected message structure.
    """
    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": (
                        "From this figure, extract the molecule names, "
                        "HOMO/LUMO energy levels, ESP information and any other "
                        "relevant properties, and return them as JSON."
                    ),
                },
                {"type": "image_url", "image_url": {"url": image_url}},
            ],
        },
    ]
    resp = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return resp.choices[0].message.content  # type: ignore[no-any-return]


def safe_parse_json_array(text: str) -> List[Dict[str, Any]]:
    """
    Parse a model output into a JSON array.

    This helper is tolerant of markdown code fences and can handle both
    array and single-object JSON.
    """
    text = text.strip()
    # Try to strip markdown ``` blocks if present
    if "```" in text:
        parts = text.split("```")
        for part in parts:
            candidate = part.strip()
            if not candidate:
                continue
            try:
                obj = json.loads(candidate)
                if isinstance(obj, list):
                    return obj
                if isinstance(obj, dict):
                    return [obj]
            except Exception:
                continue

    try:
        obj = json.loads(text)
        if isinstance(obj, list):
            return obj
        if isinstance(obj, dict):
            return [obj]
    except Exception as exc:
        logger.warning("Failed to parse JSON from LLM output: %s", exc)
    return []

