from dataclasses import dataclass
from datetime import datetime
import re
import unicodedata

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.academy import MODULES
from app.data.academy.content import Exercise, Module
from app.database.models import ExamAttempt, Lesson, PracticeResponse, UserLessonProgress
from app.services.rewards import award_once

STATUS_LABELS = {"NOT_STARTED": "Не начат", "IN_PROGRESS": "В процессе",
                 "LEARNED": "Изучен", "MASTERED": "Освоен на практике"}
PASS_PERCENT = 80


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold().replace("’", "'").replace("‘", "'")
    return " ".join(re.sub(r"[,?.!]+", " ", value).split())


def grade(exercise: Exercise, answer: str) -> bool:
    return normalize(answer) in {normalize(option) for option in exercise.answers}


@dataclass
class ModuleCard:
    module: Module
    progress: UserLessonProgress | None

    @property
    def status(self):
        return self.progress.status if self.progress else "NOT_STARTED"

    @property
    def percent(self):
        return self.progress.completion_percent if self.progress else 0


def module_cards(db: Session, user_id: int):
    rows = db.execute(select(Lesson.slug, UserLessonProgress)
                      .join(UserLessonProgress)
                      .where(UserLessonProgress.user_id == user_id)).all()
    progress = dict(rows)
    return [ModuleCard(module, progress.get(module.skill)) for module in MODULES.values()]


def lesson_state(db: Session, user_id: int, skill: str):
    module = MODULES.get(skill)
    if not module:
        raise HTTPException(404, "Модуль не найден")
    lesson_id = db.scalars(select(Lesson.id).where(Lesson.slug == skill)).one()
    return StudySession(db, user_id, lesson_id, module)


class StudySession:
    def __init__(self, db: Session, user_id: int, lesson_id: int, module: Module):
        self.db = db
        self.user_id = user_id
        self.lesson_id = lesson_id
        self.module = module
        self.progress = db.get(UserLessonProgress, (user_id, lesson_id))
        history = db.scalars(self.records(PracticeResponse).order_by(PracticeResponse.id)).all()
        self.latest = {row.exercise_key: row for row in history}
        self.solved = {row.exercise_key for row in history if row.correct}
        self.attempt = db.scalars(self.records(ExamAttempt).order_by(ExamAttempt.number.desc()).limit(1)).first()

    def records(self, model):
        return select(model).where(model.user_id == self.user_id, model.lesson_id == self.lesson_id)

    @property
    def ready(self):
        return self.progress and self.progress.material_read and all(
            item.key in self.solved for item in self.module.practice)

    @property
    def section(self):
        if not self.progress or not self.progress.material_read:
            return "theory"
        if self.attempt:
            return "exam" if self.attempt.score is None else "result"
        return "practice"

    def begin(self):
        if self.progress is None:
            self.progress = UserLessonProgress(user_id=self.user_id, lesson_id=self.lesson_id,
                                               status="IN_PROGRESS", completion_percent=0)
            self.db.add(self.progress)

    def update_percent(self):
        if self.progress.status in ("LEARNED", "MASTERED"):
            self.progress.completion_percent = 100
        else:
            units = int(self.progress.material_read) + len(self.solved)
            self.progress.completion_percent = 100 * units // (len(self.module.practice) + 2)

    def finish_theory(self):
        self.begin()
        self.progress.material_read = True
        self.update_percent()

    def practice(self, key: str, answer: str, previous: int):
        if not self.progress or not self.progress.material_read:
            raise HTTPException(409, "Сначала изучите материалы модуля")
        exercise = next((item for item in self.module.practice if item.key == key), None)
        if not exercise:
            raise HTTPException(404, "Задание не найдено")
        last = self.latest.get(key)
        if previous != (last.id if last else 0):
            return  # A repeated form must not create another response.
        correct = grade(exercise, answer)
        self.db.add(PracticeResponse(user_id=self.user_id, lesson_id=self.lesson_id, exercise_key=key,
                                     answer=answer, correct=correct))
        if correct:
            self.solved.add(key)
        self.update_percent()

    def start_exam(self, previous: int):
        if not self.ready:
            raise HTTPException(409, "Сначала завершите теорию и практику")
        if self.attempt and self.attempt.score is None:
            return
        number = self.attempt.number if self.attempt else 0
        if previous == number:
            self.attempt = ExamAttempt(user_id=self.user_id, lesson_id=self.lesson_id, number=number + 1)
            self.db.add(self.attempt)

    def answer_exam(self, number: int, key: str, answer: str):
        attempt = self.attempt
        if not attempt or attempt.number != number or attempt.score is not None:
            raise HTTPException(409, "Эта попытка уже закрыта или недоступна")
        exercise = self.module.exam[len(attempt.answers)]
        if exercise.key != key:
            raise HTTPException(409, "Обновите страницу для текущего задания")
        attempt.answers = [*attempt.answers, {"key": key, "answer": answer, "correct": grade(exercise, answer)}]
        if len(attempt.answers) == len(self.module.exam):
            correct = sum(row["correct"] for row in attempt.answers)
            attempt.score = 100 * correct // len(self.module.exam)
            self.progress.best_score = max(self.progress.best_score or 0, attempt.score)
            if attempt.score >= PASS_PERCENT and self.progress.status == "IN_PROGRESS":
                self.progress.status = "LEARNED"
                self.progress.completed_at = datetime.utcnow()
                award_once(self.db, self.user_id, "lesson_learned", self.module.skill)
            self.update_percent()


def dashboard_academy(db: Session, user_id: int):
    cards = module_cards(db, user_id)
    active = next((card for card in cards if card.status == "IN_PROGRESS"), None)
    next_card = active or next((card for card in cards if card.status == "NOT_STARTED"), None)
    history = db.execute(select(Lesson.title, ExamAttempt.number, ExamAttempt.score)
                         .join(ExamAttempt).where(ExamAttempt.user_id == user_id, ExamAttempt.score.is_not(None))
                         .order_by(ExamAttempt.id.desc())).all()
    return {"available": len(cards), "percent": sum(card.percent for card in cards) // len(cards),
            "recommended": next_card, "results": history}

