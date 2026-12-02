from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from app.data.vocabulary import normalize_term


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    handle: Mapped[str] = mapped_column(unique=True)
    display_name: Mapped[str]
    lesson_progress: Mapped[list[UserLessonProgress]] = relationship(back_populates="user")
    mission_progress: Mapped[list[UserMissionProgress]] = relationship(back_populates="user")
    relationships: Mapped[list[NPCRelationship]] = relationship(back_populates="user")
    conversations: Mapped[list[Conversation]] = relationship(back_populates="user")
    vocabulary: Mapped[list[VocabularyItem]] = relationship(back_populates="user")
    reports: Mapped[list[LearningReport]] = relationship(back_populates="user")


class Lesson(Base):
    __tablename__ = "lessons"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    summary: Mapped[str]
    progress: Mapped[list[UserLessonProgress]] = relationship(back_populates="lesson")


class Mission(Base):
    __tablename__ = "missions"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    summary: Mapped[str]
    # Historical curriculum link; access is governed by the mission definition.
    required_lesson_id: Mapped[int | None] = mapped_column(ForeignKey("lessons.id"))
    required_lesson: Mapped[Lesson | None] = relationship()
    progress: Mapped[list[UserMissionProgress]] = relationship(back_populates="mission")
    conversations: Mapped[list[Conversation]] = relationship(back_populates="mission")


class UserLessonProgress(Base):
    __tablename__ = "user_lesson_progress"
    __table_args__ = (CheckConstraint("completion_percent BETWEEN 0 AND 100"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"), primary_key=True)
    completion_percent: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(default="IN_PROGRESS")
    material_read: Mapped[bool] = mapped_column(default=False)
    best_score: Mapped[int | None]
    completed_at: Mapped[datetime | None]
    user: Mapped[User] = relationship(back_populates="lesson_progress")
    lesson: Mapped[Lesson] = relationship(back_populates="progress")


class PracticeResponse(Base):
    __tablename__ = "practice_responses"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"))
    exercise_key: Mapped[str]
    answer: Mapped[str]
    correct: Mapped[bool]


class ExamAttempt(Base):
    __tablename__ = "exam_attempts"
    __table_args__ = (UniqueConstraint("user_id", "lesson_id", "number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"))
    number: Mapped[int]
    answers: Mapped[list] = mapped_column(JSON, default=list)
    score: Mapped[int | None]


class UserMissionProgress(Base):
    __tablename__ = "user_mission_progress"
    __table_args__ = (CheckConstraint("status IN ('in_progress', 'completed')"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    mission_id: Mapped[int] = mapped_column(ForeignKey("missions.id"), primary_key=True)
    status: Mapped[str] = mapped_column(default="in_progress")
    scene_key: Mapped[str]
    user: Mapped[User] = relationship(back_populates="mission_progress")
    mission: Mapped[Mission] = relationship(back_populates="progress")


class NPCRelationship(Base):
    __tablename__ = "npc_relationships"
    __table_args__ = (CheckConstraint("trust BETWEEN -100 AND 100"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    npc_key: Mapped[str] = mapped_column(primary_key=True)
    trust: Mapped[int] = mapped_column(default=0)
    user: Mapped[User] = relationship(back_populates="relationships")


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    mission_id: Mapped[int] = mapped_column(ForeignKey("missions.id"))
    npc_key: Mapped[str]
    user: Mapped[User] = relationship(back_populates="conversations")
    mission: Mapped[Mission] = relationship(back_populates="conversations")
    messages: Mapped[list[Message]] = relationship(back_populates="conversation", order_by="Message.id")


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (CheckConstraint("role IN ('player', 'npc')"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), index=True)
    role: Mapped[str]
    body: Mapped[str]
    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class VocabularyItem(Base):
    __tablename__ = "vocabulary_items"
    __table_args__ = (UniqueConstraint("user_id", "normalized_form", "meaning_key"),
                      CheckConstraint("status IN ('NEW','LEARNING','LEARNED')"),
                      {"sqlite_autoincrement": True})
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    term: Mapped[str] = mapped_column(String(collation="NOCASE"))
    normalized_form: Mapped[str] = mapped_column(default=lambda c: normalize_term(c.get_current_parameters()["term"]))
    translation: Mapped[str | None]
    meaning_key: Mapped[str] = mapped_column(default=lambda c: normalize_term(c.get_current_parameters()["translation"]))
    status: Mapped[str] = mapped_column(default="NEW")
    added_at: Mapped[datetime | None] = mapped_column(default=datetime.utcnow)
    last_reviewed_at: Mapped[datetime | None]
    revision: Mapped[int] = mapped_column(default=0)
    user: Mapped[User] = relationship(back_populates="vocabulary")
    origins: Mapped[list[VocabularyOrigin]] = relationship(order_by="VocabularyOrigin.id", passive_deletes=True)


class VocabularyOrigin(Base):
    __tablename__ = "vocabulary_origins"
    __table_args__ = (UniqueConstraint("item_id", "reference"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("vocabulary_items.id", ondelete="CASCADE"), index=True)
    source: Mapped[str]
    reference: Mapped[str]
    example: Mapped[str | None]
    context: Mapped[str]
    lesson_id: Mapped[int | None] = mapped_column(ForeignKey("lessons.id"))
    mission_id: Mapped[int | None] = mapped_column(ForeignKey("missions.id"))
    message_id: Mapped[int | None] = mapped_column(ForeignKey("messages.id"))
    report_id: Mapped[int | None] = mapped_column(ForeignKey("learning_reports.id"))
    lesson: Mapped[Lesson | None] = relationship()
    mission: Mapped[Mission | None] = relationship()


class LearningReport(Base):
    __tablename__ = "learning_reports"
    __table_args__ = (
        UniqueConstraint("conversation_id", "mode", "criteria_version"),
        CheckConstraint("language_score BETWEEN 0 AND 100"),
        CheckConstraint("communication_score BETWEEN 0 AND 100"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.current_timestamp())
    language_score: Mapped[int | None]
    communication_score: Mapped[int | None]
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("conversations.id"))
    conversation: Mapped[Conversation | None] = relationship()
    mode: Mapped[str | None]
    criteria_version: Mapped[str | None]
    details: Mapped[dict | None] = mapped_column(JSON)
    feedback: Mapped[str]
    user: Mapped[User] = relationship(back_populates="reports")


class ExperienceAward(Base):
    __tablename__ = "experience_awards"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    event: Mapped[str] = mapped_column(primary_key=True)
    target: Mapped[str] = mapped_column(primary_key=True)
    points: Mapped[int]
    awarded_at: Mapped[datetime] = mapped_column(server_default=func.current_timestamp())


class StoryCondition(Base):
    __tablename__ = "story_conditions"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    key: Mapped[str] = mapped_column(primary_key=True)


class SkillEvidence(Base):
    __tablename__ = "skill_evidence"
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id"), primary_key=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"), primary_key=True)
    observation: Mapped[str]
    evaluator_version: Mapped[str]
    task_key: Mapped[str | None]
    recorded_at: Mapped[datetime] = mapped_column(server_default=func.current_timestamp())


class CommunicationObservation(Base):
    __tablename__ = "communication_observations"
    __table_args__ = (
        CheckConstraint("dimension IN ('clarity','question_precision','comprehension','goal','clarification')"),
        CheckConstraint("score BETWEEN 0 AND 100"),
    )
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id"), primary_key=True)
    dimension: Mapped[str] = mapped_column(primary_key=True)
    score: Mapped[int]
    rationale: Mapped[str]


class ReputationChange(Base):
    __tablename__ = "reputation_changes"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    story_event: Mapped[str] = mapped_column(primary_key=True)
    delta: Mapped[int]
    reason: Mapped[str]


class Investigation(Base):
    __tablename__ = "investigations"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    mission_id: Mapped[int] = mapped_column(ForeignKey("missions.id"), primary_key=True)
    campaign: Mapped[str]
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), unique=True)
    revision: Mapped[int] = mapped_column(default=0)
    outcome: Mapped[str | None]
    conversation: Mapped[Conversation] = relationship()


class DiscoveredClue(Base):
    __tablename__ = "discovered_clues"
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), primary_key=True)
    fact_id: Mapped[str] = mapped_column(primary_key=True)
    source_message_id: Mapped[int] = mapped_column(ForeignKey("messages.id"))
    title: Mapped[str]
    description: Mapped[str]
    discovered_at: Mapped[datetime] = mapped_column(server_default=func.current_timestamp())


class StoryTurn(Base):
    __tablename__ = "story_turns"
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    player_message_id: Mapped[int] = mapped_column(ForeignKey("messages.id"), unique=True)
    player_message: Mapped[Message] = relationship()
    # Context for later evaluation, without asserting successful use of a skill.
    practice_context: Mapped[list[str]] = mapped_column(JSON)
    hint_used: Mapped[bool | None]
    disclosed_fact: Mapped[str | None]


class HintView(Base):
    __tablename__ = "hint_views"
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)


class EvaluationJob(Base):
    __tablename__ = "evaluation_jobs"
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), primary_key=True)
    owner: Mapped[str]
    expires: Mapped[float]


class LiveCallSlot(Base):
    __tablename__ = "live_call_slots"
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), primary_key=True)
    owner: Mapped[str | None]
    expires: Mapped[float]
    next_allowed: Mapped[float]


class VocabularyEvidence(Base):
    __tablename__ = "vocabulary_evidence"
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id"), primary_key=True)
    skill: Mapped[str] = mapped_column(primary_key=True)
    observation: Mapped[str]
    evaluator_version: Mapped[str]
    recorded_at: Mapped[datetime] = mapped_column(server_default=func.current_timestamp())

