from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.data.catalog import DEMO_HANDLE
from app.data.academy import MODULES
from app.database.models import Lesson, User, UserLessonProgress, UserMissionProgress, VocabularyItem
from app.database.session import get_session
from app.schemas.dashboard import DashboardSummary


def current_user(session: Session = Depends(get_session)) -> User:
    return session.scalars(select(User).where(User.handle == DEMO_HANDLE)).one()


def dashboard_summary(session: Session, user: User) -> DashboardSummary:
    def count(model, *filters):
        query = select(func.count()).select_from(model).where(model.user_id == user.id, *filters)
        return session.scalar(query)

    return DashboardSummary(
        display_name=user.display_name,
        completed_lessons=count(UserLessonProgress, UserLessonProgress.status.in_(("LEARNED", "MASTERED")),
                                UserLessonProgress.lesson_id.in_(select(Lesson.id).where(Lesson.slug.in_(MODULES)))),
        completed_missions=count(UserMissionProgress, UserMissionProgress.status == "completed"),
        vocabulary_size=count(VocabularyItem),
    )

