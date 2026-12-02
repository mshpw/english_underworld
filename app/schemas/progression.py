from pydantic import BaseModel, ConfigDict, Field


class VerifiedSkillUse(BaseModel):
    """Server-side observation accepted after evaluator and story validation."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    message_id: int = Field(gt=0)
    skill: str = Field(min_length=1)
    observation: str = Field(min_length=1, max_length=1000)
    evaluator_version: str = Field(min_length=1, max_length=100)

