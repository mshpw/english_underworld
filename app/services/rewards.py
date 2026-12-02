from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from app.data.progression import REWARDS
from app.database.models import ExperienceAward, Lesson, Mission, UserLessonProgress, UserMissionProgress


def award_once(connection, user_id: int, event: str, target: str):
    connection.execute(insert(ExperienceAward).values(
        user_id=user_id, event=event, target=target, points=REWARDS[event]
    ).on_conflict_do_nothing(index_elements=["user_id", "event", "target"]))


def credit_existing_achievements(conn):
    skills = select(UserLessonProgress.user_id, Lesson.slug, UserLessonProgress.status).join(
        Lesson, UserLessonProgress.lesson_id == Lesson.id
    ).where(UserLessonProgress.status.in_(("LEARNED", "MASTERED")))
    for user_id, skill, status in conn.execute(skills):
        award_once(conn, user_id, "lesson_learned", skill)
        if status == "MASTERED":
            award_once(conn, user_id, "skill_mastered", skill)
    completed = select(UserMissionProgress.user_id, Mission.slug).join(
        Mission, UserMissionProgress.mission_id == Mission.id
    ).where(UserMissionProgress.status == "completed")
    for user_id, mission in conn.execute(completed):
        award_once(conn, user_id, "mission_completed", mission)

