"""Reuse model replies across rebuilds, keyed by everything the model was shown.

A reply is cached under the hash of the model identity, the system prompt and the full user
prompt, which contains the stop's code, its callers and callees and the previous stop's summary.
Any change to those produces a different key, so an unchanged stop is never re-asked while an
edited one is. Only replies that parsed as a narration are stored (never failures or malformed
text), and a cached reply is grounded against the current symbol table again on every use.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel

from codetour.narrate.client import ChatClient
from codetour.scan.cache import ParseCache

NAMESPACE = "narrate-v1"


class CachedReply(BaseModel):
    reply: str


def client_identity(client: ChatClient) -> str:
    """What distinguishes one model from another for caching: its model name and endpoint."""
    model = getattr(client, "model", None)
    base_url = getattr(client, "base_url", None)
    if isinstance(model, str) and model:
        return f"{base_url if isinstance(base_url, str) else ''}|{model}"
    return type(client).__qualname__


class NarrationCache:
    def __init__(self, root: str | Path, identity: str) -> None:
        self._store = ParseCache(root, NAMESPACE)
        self._identity = identity

    @property
    def hits(self) -> int:
        return self._store.hits

    def key(self, system: str, prompt: str) -> str:
        payload = json.dumps([self._identity, system, prompt], ensure_ascii=False)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def get(self, system: str, prompt: str) -> str | None:
        cached = self._store.get(self.key(system, prompt), CachedReply)
        return cached.reply if cached else None

    def put(self, system: str, prompt: str, reply: str) -> None:
        self._store.put(self.key(system, prompt), CachedReply(reply=reply))
