from dataclasses import dataclass


@dataclass(frozen=True)
class Fact:
    title: str
    description: str
    reply: str
    requires: tuple[str, ...] = ()
    min_trust: int = -5
    waiting: str = "One thing at a time. Ask me about what I saw first."
    practice: tuple[str, ...] = ("question_formation",)
    spoken: str = ""
    corrects: tuple[str, ...] = ()


@dataclass(frozen=True)
class Objective:
    label: str
    fact: str
    hint: str
    optional: bool = False


@dataclass(frozen=True)
class Character:
    key: str
    name: str
    alias: str
    identity_fact: str
    age: int
    occupation: str
    biography: str = ""
    voice: str = ""
    motivation: str = ""
    interests: str = ""
    fears: str = ""


@dataclass(frozen=True)
class Scene:
    key: str
    title: str
    introduction: str
    npc: Character
    opening: str
    # The scene's witness can disclose exactly this mapping of intent to fact.
    disclosures: dict[str, str]
    # Ordered alternatives; each group needs a word or phrase from every slot.
    patterns: dict[str, tuple[tuple[str, ...], ...]]


@dataclass(frozen=True)
class Case:
    campaign: str
    chapter: str
    scene: Scene
    facts: dict[str, Fact]
    objectives: tuple[Objective, ...]
    consequences: dict[str, tuple[str, str]]

