from dataclasses import dataclass
from typing import Literal

from app.data.academy import MODULES

LEVELS = ("NOT_STARTED", "IN_PROGRESS", "LEARNED", "MASTERED")
REWARDS = {"lesson_learned": 100, "mission_completed": 250, "skill_mastered": 150}
MASTERY_EXAMPLES = 3


@dataclass(frozen=True)
class Requirement:
    kind: Literal["skill", "mission", "condition"]
    key: str
    minimum: str = "LEARNED"
    label: str = ""

    def __post_init__(self):
        if self.kind not in ("skill", "mission", "condition"):
            raise ValueError(f"Unknown requirement: {self.kind}")
        if self.kind == "skill" and (self.key not in MODULES or self.minimum not in LEVELS):
            raise ValueError(f"Invalid skill requirement: {self.key} / {self.minimum}")


@dataclass(frozen=True)
class MissionDefinition:
    title: str
    summary: str
    requirements: tuple[Requirement, ...]
    chapter: str = "The City Never Forgets"


MISSIONS = {
    "the_night_call": MissionDefinition(
        "The Night Call",
        "Владелец детективного агентства исчез. Поздно вечером звонит мужчина, который утверждает, "
        "что видел пропавшего детектива. Расспросите свидетеля и выясните обстоятельства исчезновения.",
        (Requirement("skill", "present_simple"), Requirement("skill", "past_simple"),
         Requirement("skill", "question_formation")),
    ),
}

