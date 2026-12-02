from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


Skill = Literal["present_simple", "past_simple", "question_formation"]
Category = Literal["grammar", "vocabulary", "sentence_structure", "naturalness", "clarity", "comprehension"]
Note = Annotated[str, Field(pattern=r"^[\s\S]{1,800}$")]
Short = Annotated[str, Field(pattern=r"^[\s\S]{1,160}$")]
MessageId = Annotated[int, Field(gt=0)]


class Checked(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Observation(Checked):
    message_id: MessageId
    quote: Note
    points: Literal[0, 50, 100]
    explanation_ru: Note
    # For comprehension, cite what the witness said BEFORE this user message.
    prior_npc_quote: Note | None


class Assessment(Checked):
    category: Category
    observations: list[Observation] = Field(max_length=8)


class Feedback(Checked):
    message_id: MessageId
    original_text: Note
    error_fragment: Note
    corrected_text: Note | None
    error_category: Literal["tense", "agreement", "auxiliary", "article", "preposition", "negation",
                            "word_choice", "word_order", "coherence", "register", "other"]
    related_skill_id: Skill | None
    severity: Literal["minor", "moderate", "major"]
    explanation_ru: Note
    grammar_rule: Note
    additional_example: Note
    feedback_type: Literal["grammar_error", "vocabulary_error", "structural_error", "ambiguity", "style_suggestion"]
    communication_impact: Literal["none", "minor", "significant"]


class SkillUse(Checked):
    message_id: MessageId
    skill: Skill
    quote: Note
    use: Literal["correct", "incorrect", "not_used"]
    explanation_ru: Note


class WordSuggestion(Checked):
    message_id: MessageId
    speaker: Literal["player", "npc"]
    term: Short
    translation_ru: Short
    context: Note
    example: Note
    reason_ru: Note


class LanguageEvaluationResult(Checked):
    analyzed_message_ids: list[MessageId] = Field(max_length=24)
    assessments: list[Assessment] = Field(min_length=6, max_length=6)
    detected_errors: list[Feedback] = Field(max_length=24)
    skill_evidence: list[SkillUse] = Field(max_length=48)
    strengths: list[Note] = Field(max_length=6)
    weaknesses: list[Note] = Field(max_length=6)
    recommended_lesson_ids: list[Skill] = Field(max_length=3)
    recommended_practice: list[Note] = Field(max_length=5)
    suggested_vocabulary: list[WordSuggestion] = Field(max_length=8)
    overall_feedback_ru: Note
