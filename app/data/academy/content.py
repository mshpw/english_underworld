from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    title: str
    theory: str
    formula: str
    example: str
    translation: str
    mistake: str
    correction: str


@dataclass(frozen=True)
class Exercise:
    key: str
    kind: str
    prompt: str
    answers: tuple[str, ...]
    explanation: str
    rule: int  # One-based reference to the rule in this module.
    options: tuple[str, ...] = ()


@dataclass(frozen=True)
class Module:
    skill: str
    title: str
    summary: str
    purpose: str
    rules: tuple[Rule, ...]
    vocabulary: tuple[tuple[str, str], ...]
    practice: tuple[Exercise, ...]
    exam: tuple[Exercise, ...]

