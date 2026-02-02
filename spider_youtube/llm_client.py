from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import requests

from env_utils import getenv_any


class LLMConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class LLMSettings:
    base_url: str
    model: str
    api_key: str

    @property
    def normalized_base_url(self) -> str:
        return (self.base_url or "").rstrip("/")


def resolve_llm_settings(config=None) -> Optional[LLMSettings]:
    """
    Resolve settings from environment and optionally `config.ini`:
    - OPENAI_API_KEY (required to enable)
    - OPENAI_BASE_URL / DEFAULT_OPENAI_BASE_URL
    - OPENAI_MODEL / DEFAULT_MODEL
    - config.ini [LLM] OpenAI_base_url / Model (lowest priority)
    """
    api_key = getenv_any("OPENAI_API_KEY")
    if not api_key:
        return None

    base_url = getenv_any("OPENAI_BASE_URL", "DEFAULT_OPENAI_BASE_URL")
    model = getenv_any("OPENAI_MODEL", "DEFAULT_MODEL")

    if config is not None and (not base_url or not model) and getattr(config, "has_section", None):
        if config.has_section("LLM"):
            section = config["LLM"]
            base_url = base_url or (section.get("OpenAI_base_url") or section.get("Base_url") or "").strip()
            model = model or (section.get("Model") or "").strip()

    base_url = (base_url or "").strip()
    model = (model or "").strip()
    if not base_url:
        raise LLMConfigError("Missing LLM base url (set OPENAI_BASE_URL or DEFAULT_OPENAI_BASE_URL).")
    if not model:
        raise LLMConfigError("Missing LLM model (set OPENAI_MODEL or DEFAULT_MODEL).")

    return LLMSettings(base_url=base_url, model=model, api_key=api_key)


class OpenAICompatClient:
    """
    Minimal OpenAI-compatible chat client using HTTP requests.
    Works with standard /v1/chat/completions APIs (including many proxies).
    """

    def __init__(self, settings: LLMSettings):
        self._settings = settings

    def chat(
        self,
        messages: List[Dict[str, Any]],
        *,
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        timeout: float = 60,
        extra: Optional[Dict[str, Any]] = None,
    ) -> str:
        if not isinstance(messages, list) or not messages:
            raise ValueError("messages must be a non-empty list")

        url = f"{self._settings.normalized_base_url}/v1/chat/completions"
        payload: Dict[str, Any] = {
            "model": model or self._settings.model,
            "messages": messages,
            "temperature": float(temperature),
        }
        if max_tokens is not None:
            payload["max_tokens"] = int(max_tokens)
        if extra:
            payload.update(extra)

        headers = {
            "Authorization": f"Bearer {self._settings.api_key}",
            "Content-Type": "application/json",
        }
        resp = requests.post(url, headers=headers, data=json.dumps(payload), timeout=timeout)
        resp.raise_for_status()
        data = resp.json()

        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError(f"LLM response missing choices: {data}")
        msg = (choices[0] or {}).get("message") or {}
        content = msg.get("content")
        if content is None:
            raise RuntimeError(f"LLM response missing message content: {data}")
        return str(content)

