"""A small OpenAI-compatible chat client. Provider-neutral: any base URL, Ollama by default."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

DEFAULT_BASE_URL = "http://localhost:11434/v1"
DEFAULT_API_KEY = "ollama"


class ChatError(RuntimeError):
    """The model could not be reached or answered with something that is not a chat completion."""


class ChatClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


@dataclass(frozen=True)
class OpenAICompatClient:
    base_url: str
    model: str
    api_key: str = DEFAULT_API_KEY
    timeout: float = 120.0

    @classmethod
    def from_env(
        cls,
        env: Mapping[str, str] | None = None,
        *,
        model: str | None = None,
        base_url: str | None = None,
    ) -> OpenAICompatClient | None:
        """``None`` when no model is configured, which means template narration."""
        source = os.environ if env is None else env
        name = model or source.get("CODETOUR_MODEL")
        if not name:
            return None
        return cls(
            base_url=(base_url or source.get("CODETOUR_BASE_URL") or DEFAULT_BASE_URL).rstrip("/"),
            model=name,
            api_key=source.get("CODETOUR_API_KEY", DEFAULT_API_KEY),
        )

    def complete(self, system: str, user: str) -> str:
        body = json.dumps(
            {
                "model": self.model,
                "temperature": 0.2,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            }
        ).encode()
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read())
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
            raise ChatError(f"model request to {self.base_url} failed: {error}") from error
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise ChatError("model reply has no choices[0].message.content") from error
        if not isinstance(content, str):
            raise ChatError("model reply content is not text")
        return content
