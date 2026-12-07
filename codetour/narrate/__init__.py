"""Grounded narration: model-written when available, always checked against the symbol table."""

from codetour.narrate.client import ChatClient, ChatError, OpenAICompatClient
from codetour.narrate.identifiers import check_sentences, identifiers_in, vocabulary
from codetour.narrate.narrator import (
    ModelNarration,
    NarrationReport,
    ground,
    narrate_tour,
    parse_reply,
)
from codetour.narrate.prompt import build_prompt
from codetour.narrate.template import chapter_summary, template_narration

__all__ = [
    "ChatClient",
    "ChatError",
    "ModelNarration",
    "NarrationReport",
    "OpenAICompatClient",
    "build_prompt",
    "chapter_summary",
    "check_sentences",
    "ground",
    "identifiers_in",
    "narrate_tour",
    "parse_reply",
    "template_narration",
    "vocabulary",
]
