from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class NPCResult(BaseModel):
    """Proposed witness line and disclosures, checked again before persistence."""
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")
    npc_message: str = Field(min_length=1, max_length=1000)
    understood_intent: str = Field(max_length=80)
    revealed_fact_ids: tuple[str, ...] = Field(default=(), max_length=4)
    requires_clarification: bool = False


class PlayerTurn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision: int = Field(ge=0)
    message: str = Field(min_length=1, max_length=800)


class LiveNPCResult(NPCResult):
    """All fields are required by the Responses API strict JSON schema."""
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, revalidate_instances="always")
    npc_message: str = Field(pattern=r"^[\s\S]{0,220}$")
    understood_intent: str = Field(pattern=r"^[a-z_]{1,80}$")
    understood_meaning: str = Field(pattern=r"^[\s\S]{1,240}$")
    communication_clarity: Literal["clear", "ambiguous", "unclear"]
    requires_clarification: bool
    revealed_fact_ids: tuple[str, ...] = Field(max_length=1)
    proposed_story_events: tuple[str, ...] = Field(max_length=1)
    interaction_type: Literal["neutral_question", "respectful_question", "clarification", "contradiction_detected",
                              "accusation", "intimidation", "irrelevant_message", "conversation"]

