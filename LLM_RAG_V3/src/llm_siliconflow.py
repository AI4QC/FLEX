import json
import logging
import re
from typing import Any, Dict, List, Optional

from openai import OpenAI

from .config import SILICONFLOW_BASE_URL, get_siliconflow_api_key, load_api_keys


logger = logging.getLogger(__name__)


def _safe_model_dump(obj: Any) -> Any:
    """
    Convert OpenAI SDK response objects into plain Python structures for logging.
    """
    try:
        if hasattr(obj, "model_dump"):
            return obj.model_dump()
    except Exception:
        pass
    return obj


def _extract_text_from_choice(choice: Any) -> str:
    """
    Extract text content from an OpenAI-compatible choice object with
    fallbacks for backend-specific response shapes.
    """
    message = getattr(choice, "message", None)
    content = getattr(message, "content", None) if message is not None else None
    if isinstance(content, str) and content.strip():
        return content

    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str) and text.strip():
                    parts.append(text)
        if parts:
            return "\n".join(parts)

    choice_dump = _safe_model_dump(choice)
    if isinstance(choice_dump, dict):
        message_dump = choice_dump.get("message", {})
        if isinstance(message_dump, dict):
            for key in ("content", "text", "output_text"):
                value = message_dump.get(key)
                if isinstance(value, str) and value.strip():
                    logger.warning(
                        "Recovered text from fallback message field '%s'.",
                        key,
                    )
                    return value
                if isinstance(value, list):
                    parts = []
                    for item in value:
                        if isinstance(item, dict):
                            text = item.get("text")
                            if isinstance(text, str) and text.strip():
                                parts.append(text)
                    if parts:
                        logger.warning(
                            "Recovered text from fallback message field '%s' list payload.",
                            key,
                        )
                        return "\n".join(parts)
            reasoning_value = message_dump.get("reasoning_content")
            if isinstance(reasoning_value, str) and reasoning_value.strip():
                logger.warning(
                    "Response contained reasoning_content but no final content. finish_reason=%s reasoning_snippet=%s",
                    getattr(choice, "finish_reason", None),
                    reasoning_value[:500].replace("\n", " "),
                )
        for key in ("text", "output_text"):
            value = choice_dump.get(key)
            if isinstance(value, str) and value.strip():
                logger.warning(
                    "Recovered text from fallback choice field '%s'.",
                    key,
                )
                return value

    finish_reason = getattr(choice, "finish_reason", None)
    logger.warning(
        "LLM response contained no usable message.content. finish_reason=%s choice=%s",
        finish_reason,
        json.dumps(choice_dump, ensure_ascii=False, default=str)[:2000],
    )
    return ""


def create_siliconflow_client() -> OpenAI:
    """
    Create an OpenAI-compatible client for the SiliconFlow endpoint.
    """
    api_keys = load_api_keys()
    api_key = get_siliconflow_api_key(api_keys)
    client = OpenAI(api_key=api_key, base_url=SILICONFLOW_BASE_URL)
    return client


def call_siliconflow_text(
    client: OpenAI,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.1,
    max_tokens: int = 2048,
    timeout: Optional[float] = None,
    extra_body: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Call a SiliconFlow chat model in text-only mode and return the response content.
    """
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
        extra_body=extra_body or {},
    )
    return _extract_text_from_choice(resp.choices[0])


def call_siliconflow_image(
    client: OpenAI,
    model: str,
    system_prompt: str,
    user_prompt: str,
    image_url: str,
    temperature: float = 0.1,
    max_tokens: int = 2048,
    timeout: Optional[float] = None,
    extra_body: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Call a SiliconFlow chat model in multimodal text+image mode.

    The `image_url` can be an HTTP(S) URL or a `data:` URL containing
    base64-encoded image data, depending on the SiliconFlow model's
    capabilities.
    """
    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": user_prompt},
                {"type": "image_url", "image_url": {"url": image_url}},
            ],
        },
    ]
    resp = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
        extra_body=extra_body or {},
    )
    return _extract_text_from_choice(resp.choices[0])


def safe_parse_json_array(text: str) -> List[Dict[str, Any]]:
    """
    Robustly parse LLM output into a list of JSON objects.

    Strategies:
    1. Strip Markdown code fences (```json ... ```).
    2. Try parsing as a standard JSON list or single object.
    3. Try parsing as "JSON Lines" (multiple objects separated by newlines/spaces).
    4. Fallback: extract valid JSON objects using regex.
    """
    raw = text.strip()

    # Strategy 1: clean Markdown code blocks like ```json ... ``` or ``` ... ```.
    if "```" in raw:
        pattern = r"```(?:\w+)?\s+(.*?)```"
        match = re.search(pattern, raw, re.DOTALL)
        if match:
            raw = match.group(1).strip()

    # Strategy 2: direct parse (standard array or single object).
    try:
        obj = json.loads(raw)
        if isinstance(obj, list):
            return obj
        if isinstance(obj, dict):
            return [obj]
    except json.JSONDecodeError:
        pass

    # Strategy 3: handle "JSON Lines" or "comma-missing list".
    # E.g. {"a":1}\n{"b":2}  ->  [{"a":1},{"b":2}]
    try:
        fixed_raw = "[" + raw.replace("}\n{", "},{").replace("}{", "},{") + "]"
        obj = json.loads(fixed_raw)
        if isinstance(obj, list):
            return obj
    except json.JSONDecodeError:
        pass

    # Strategy 4: regex extraction of individual objects.
    objs: List[Dict[str, Any]] = []
    for match in re.finditer(r"\{.*?\}", raw, flags=re.DOTALL):
        candidate = match.group(0)
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):
                objs.append(obj)
        except Exception:
            continue

    if objs:
        if len(objs) > 1:
            logger.debug(
                "Parsed %d objects via regex extraction (likely JSON-lines style output).",
                len(objs),
            )
        return objs

    # Strategy 5: total failure - only warn when nothing at all could be parsed.
    if raw:
        logger.warning(
            "Failed to parse any JSON from LLM output. Raw text snippet: %s...",
            raw[:100].replace("\n", " "),
        )

    return []
