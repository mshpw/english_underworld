from dataclasses import dataclass
import re
from typing import Protocol

from app.data.story.content import Scene
from app.schemas.story import NPCResult


@dataclass(frozen=True)
class NPCContext:
    scene: Scene
    discovered: frozenset[str]
    trust: int
    # (role, body) pairs in chronological order.
    history: tuple[tuple[str, str], ...]
    allowed_replies: dict[str, NPCResult]
    known_facts: dict[str, str]
    corrections: dict[str, str]


class NPCProvider(Protocol):
    def respond(self, message: str, context: NPCContext) -> NPCResult: ...


def words(message: str) -> str:
    return " ".join(re.findall(r"[a-z]+(?:'[a-z]+)?", message.lower().replace("’", "'")))


def has_phrase(line: str, variants: str) -> bool:
    return any(f" {phrase} " in f" {line} " for phrase in variants.split("|"))


def manner(message: str) -> str:
    line = words(message)
    for tone, phrases in (
        ("pressure", "shut up|or else|i will hurt you|i'll hurt you|you better talk"),
        ("accusation", "you are lying|you're lying|you killed him|you liar|you're a liar"),
        ("manipulation", "pretend you saw|make up a story|say what i want|i will pay you|i'll pay you"),
        ("respect", "please|thank you|take your time|i understand|i'm sorry|sorry"),
    ):
        if has_phrase(line, phrases):
            return tone
    return "neutral"


class MockNPCProvider:
    def respond(self, message: str, context: NPCContext) -> NPCResult:
        line = words(message)
        question = has_phrase(line, "who|who's|where|when|what|why|how|which|did|was|were|is|are|can|could|does|do|describe|tell me|explain|any leads")
        if question or has_phrase(line, "doesn't add up|does not add up|you said|contradiction"):
            for intent, alternatives in context.scene.patterns.items():
                if any(all(has_phrase(line, slot) for slot in slots) for slots in alternatives):
                    return context.allowed_replies[intent]
        return context.allowed_replies["unclear"]

