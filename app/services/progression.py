from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.data.academy import MODULES
from app.data.progression import LEVELS, MASTERY_EXAMPLES, MISSIONS, Requirement
from app.database.models import (
    Conversation, DiscoveredClue, ExperienceAward, LearningReport, Lesson, Message, Mission, SkillEvidence, StoryCondition,
    StoryTurn, UserLessonProgress, UserMissionProgress, VocabularyEvidence,
)
from app.schemas.progression import VerifiedSkillUse
from app.services.rewards import award_once
from app.services.evaluation_rules import OBJECTIVE_ERRORS, VERSION, normalized, subject_key, supports_skill

MISSION_LABELS = {"LOCKED": "Заблокирована", "AVAILABLE": "Доступна",
                  "IN_PROGRESS": "В процессе", "COMPLETED": "Завершена"}


@dataclass(frozen=True)
class RequirementCheck:
    rule: Requirement
    label: str
    met: bool
    current: str | None = None


@dataclass
class MissionAccess:
    mission: Mission
    chapter: str
    status: str
    checks: list[RequirementCheck]

    @property
    def missing(self):
        return [check for check in self.checks if not check.met]


class MissionLocked(HTTPException):
    def __init__(self, access: MissionAccess):
        self.access = access
        super().__init__(403, "Требуется: " + ", ".join(check.label for check in access.missing))


class Progression:
    """One user's snapshot, created afresh for each request or story command."""

    def __init__(self, db: Session, user_id: int):
        self.db = db
        self.user_id = user_id
        self.skills = dict(db.execute(select(Lesson.slug, UserLessonProgress.status)
                                      .join(UserLessonProgress).where(UserLessonProgress.user_id == user_id)).all())
        self.catalog = {m.slug: m for m in db.scalars(select(Mission).where(Mission.slug.in_(MISSIONS)))}
        self.story = dict(db.execute(select(Mission.slug, UserMissionProgress.status)
                                     .join(UserMissionProgress).where(UserMissionProgress.user_id == user_id)).all())
        self.conditions = set(db.scalars(select(StoryCondition.key).where(StoryCondition.user_id == user_id)))

    def check(self, rule: Requirement) -> RequirementCheck:
        if rule.kind == "skill":
            status = self.skills.get(rule.key, "NOT_STARTED")
            met = status in LEVELS and LEVELS.index(status) >= LEVELS.index(rule.minimum)
            return RequirementCheck(rule, MODULES[rule.key].title.split(":")[0], met, status)
        if rule.kind == "mission":
            title = MISSIONS[rule.key].title
            return RequirementCheck(rule, rule.label or title, self.story.get(rule.key) == "completed")
        return RequirementCheck(rule, rule.label or rule.key, rule.key in self.conditions)

    def access(self, slug: str) -> MissionAccess:
        if slug not in self.catalog:
            raise HTTPException(404, "Миссия не найдена")
        definition = MISSIONS[slug]
        checks = [self.check(rule) for rule in definition.requirements]
        status = self.story.get(slug, "available").upper() if all(check.met for check in checks) else "LOCKED"
        return MissionAccess(self.catalog[slug], definition.chapter, status, checks)

    def missions(self):
        return [self.access(slug) for slug in MISSIONS]

    def require_access(self, slug: str) -> MissionAccess:
        access = self.access(slug)
        if access.status == "LOCKED":
            raise MissionLocked(access)
        return access

    def dashboard(self):
        missions = self.missions()
        next_mission = next((mission for status in ("IN_PROGRESS", "AVAILABLE", "LOCKED")
                             for mission in missions if mission.status == status), None)
        xp = self.db.scalar(select(func.coalesce(func.sum(ExperienceAward.points), 0))
                            .where(ExperienceAward.user_id == self.user_id))
        return {"xp": xp, "mastered": sum(self.skills.get(key) == "MASTERED" for key in MODULES),
                "next_mission": next_mission}


def skill_opportunities():
    result = {key: [] for key in MODULES}
    for slug, mission in MISSIONS.items():
        for rule in mission.requirements:
            if rule.kind == "skill":
                result[rule.key].append((slug, mission.title))
    return result


def start_mission(db: Session, user_id: int, slug: str, scene: str):
    """Trusted story commands participate in the caller's write transaction."""
    access = Progression(db, user_id).require_access(slug)
    if access.status == "AVAILABLE":
        db.execute(insert(UserMissionProgress).values(user_id=user_id, mission_id=access.mission.id,
                   status="in_progress", scene_key=scene).on_conflict_do_nothing())


def complete_mission(db: Session, user_id: int, slug: str):
    access = Progression(db, user_id).require_access(slug)
    if access.status == "AVAILABLE":
        raise ValueError("Mission must be started before completion")
    progress = db.get(UserMissionProgress, (user_id, access.mission.id))
    progress.status = "completed"
    award_once(db, user_id, "mission_completed", slug)


def recurring_skill_error(db, user_id, skill):
    examples = {}
    reports = db.scalars(select(LearningReport.details).where(
        LearningReport.user_id == user_id, LearningReport.mode == "openai", LearningReport.criteria_version == VERSION))
    for details in reports:
        for error in details["analysis"]["detected_errors"]:
            if (error["related_skill_id"] == skill and error["feedback_type"] in OBJECTIVE_ERRORS
                    and error["severity"] in ("moderate", "major")):
                examples.setdefault(error["error_category"], set()).add(error["message_id"])
    return any(len(ids) >= 2 for ids in examples.values())


def record_verified_use(db: Session, user_id: int, result: VerifiedSkillUse):
    """Internal handoff for a trusted evaluator. An HTTP client cannot submit evidence."""
    msg = db.get(Message, result.message_id)
    if not msg or msg.role != "player" or msg.conversation.user_id != user_id:
        raise ValueError("Evidence must refer to this player's message")
    access = Progression(db, user_id).require_access(msg.conversation.mission.slug)
    if access.status not in ("IN_PROGRESS", "COMPLETED"):
        raise ValueError("Evidence requires a started mission")
    if result.skill.startswith("vocabulary:"):
        turn = db.scalar(select(StoryTurn).where(StoryTurn.player_message_id == msg.id))
        if not turn or result.skill not in turn.practice_context:
            raise ValueError("Vocabulary evidence must match the context of this turn")
        db.execute(insert(VocabularyEvidence).values(**result.model_dump()).on_conflict_do_nothing())
        return
    lesson_id = db.scalar(select(Lesson.id).where(Lesson.slug == result.skill))
    progress = db.get(UserLessonProgress, (user_id, lesson_id)) if result.skill in MODULES else None
    if not progress or progress.status not in ("LEARNED", "MASTERED"):
        raise ValueError("Skill must be learned before practical confirmation")
    turn = db.scalar(select(StoryTurn).where(StoryTurn.player_message_id == msg.id))
    if not turn or turn.hint_used is not False or result.skill not in turn.practice_context:
        return
    witness = db.scalar(select(Message).where(Message.conversation_id == msg.conversation_id,
                        Message.id > msg.id).order_by(Message.id).limit(1))
    clue = db.scalar(select(DiscoveredClue).where(DiscoveredClue.source_message_id == witness.id)) if witness and witness.role == "npc" else None
    if not supports_skill(result.skill, msg.body):
        return
    # A correct attempt can be useful evidence even if it did not unlock a clue.
    topic = turn.disclosed_fact or (clue.fact_id if clue else None)
    task = f"{msg.conversation.mission.slug}/{topic}" if topic else subject_key(msg.body)
    if not task:
        return
    previous = db.execute(select(Message.body, SkillEvidence.task_key).join(SkillEvidence).join(Conversation)
                          .where(Conversation.user_id == user_id, SkillEvidence.lesson_id == lesson_id,
                                 SkillEvidence.task_key.is_not(None))).all()
    if any(normalized(body) == normalized(msg.body) or key == task for body, key in previous):
        return
    added = db.execute(insert(SkillEvidence).values(
        message_id=msg.id, lesson_id=lesson_id, observation=result.observation,
        evaluator_version=result.evaluator_version, task_key=task).on_conflict_do_nothing())
    if added.rowcount and len(previous) + 1 >= MASTERY_EXAMPLES and not recurring_skill_error(db, user_id, result.skill):
        progress.status = "MASTERED"
        award_once(db, user_id, "skill_mastered", result.skill)

