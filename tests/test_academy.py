from concurrent.futures import ThreadPoolExecutor
from html import unescape
import sqlite3

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.data.academy import MODULES
from app.database.models import ExamAttempt, Lesson, Mission, PracticeResponse, UserLessonProgress
from app.main import create_app
from app.services.academy import grade

FORM = {"Content-Type": "application/x-www-form-urlencoded"}


def send(client, skill, action, **data):
    return client.post(f"/academy/{skill}/{action}", data=data, headers=FORM)


@pytest.fixture
def settings(tmp_path):
    return Settings(database_path=tmp_path / "academy.sqlite3")


@pytest.mark.parametrize("module", MODULES.values(), ids=list(MODULES))
def test_content_and_grading(module):
    kinds = {"choice", "builder", "blank", "correction", "translation"}
    assert 10 <= len(module.vocabulary) <= 15
    assert len(module.practice) >= 8 and len(module.exam) >= 5
    assert {q.kind for q in module.practice} == kinds
    questions = module.practice + module.exam
    assert len({q.key for q in questions}) == len(questions)
    assert len({q.prompt for q in questions}) == len(questions)
    for q in questions:
        assert 1 <= q.rule <= len(module.rules)
        assert not grade(q, "wrong answer")
        for accepted in q.answers:
            messy = "  " + accepted.upper().replace(" ", "   ").replace("'", "’") + "! "
            assert grade(q, messy)
        if q.kind == "translation":
            assert len(q.answers) >= 2
        if q.kind == "choice":
            assert sum(grade(q, word) for word in q.options) == 1
        if q.kind == "builder":
            assert sorted(q.options) == sorted(q.answers[0].rstrip(".?").split())


def practice_all(client, module):
    skill = module.skill
    assert send(client, skill, "begin").status_code == 200
    assert send(client, skill, "start-exam", previous=0).status_code == 409
    assert send(client, skill, "read").status_code == 200
    for q in module.practice:
        response = send(client, skill, "practice", key=q.key, answer=q.answers[-1], previous=0)
        assert response.status_code == 200
        assert "Верно" in response.text and q.explanation in unescape(response.text)
    assert "Начать тест" in response.text


def take_exam(client, module, number, correct):
    response = send(client, module.skill, "start-exam", previous=number - 1)
    assert f"Попытка {number}" in response.text
    for index, q in enumerate(module.exam):
        response = send(client, module.skill, "answer", number=number, key=q.key,
                        answer=q.answers[-1] if index < correct else "wrong")
        assert response.status_code == 200
        assert q.explanation in unescape(response.text)
    return response


@pytest.mark.parametrize("module", MODULES.values(), ids=list(MODULES))
def test_learning_cycle_and_retake(settings, module):
    with TestClient(create_app(settings)) as client:
        assert "Не начат" in client.get("/academy").text
        practice_all(client, module)
        result = take_exam(client, module, 1, 3)
        assert "Результат · 60%" in result.text
        assert "В процессе" in result.text
    with TestClient(create_app(settings)) as client:
        assert "Результат · 60%" in client.get("/academy/" + module.skill).text
        result = take_exam(client, module, 2, 4)
        assert "Результат · 80%" in result.text and "Изучен" in result.text
        with Session(client.app.state.engine) as db:
            date = db.scalars(select(UserLessonProgress)).one().completed_at
            assert date is not None
        take_exam(client, module, 3, 5)
        take_exam(client, module, 4, 1)
        with Session(client.app.state.engine) as db:
            progress = db.scalars(select(UserLessonProgress)).one()
            assert (progress.best_score, progress.status, progress.completion_percent) == (100, "LEARNED", 100)
            assert progress.completed_at == date
            attempts = db.scalars(select(ExamAttempt).order_by(ExamAttempt.number)).all()
            assert [a.score for a in attempts] == [60, 80, 100, 20]
            assert attempts[0].answers[-1]["answer"] == "wrong"
        home = client.get("/").text
        assert "Изучено модулей: 1 из 3" in home and "попытка 3 · <strong>100%" in home
        assert "Общий прогресс — 33%" in home


def test_retries_tampering_and_resume(settings):
    module = MODULES["present_simple"]
    skill = module.skill
    first = module.practice[0]
    with TestClient(create_app(settings)) as client:
        send(client, skill, "begin")
        send(client, skill, "read")
        reply = send(client, skill, "practice", key=first.key, answer="incorrect", previous=0)
        assert "Пока неверно" in reply.text and first.explanation in reply.text
        send(client, skill, "practice", key=first.key, answer="incorrect", previous=0)
        with Session(client.app.state.engine) as db:
            saved = db.scalars(select(PracticeResponse)).one()
            revision = saved.id
            assert not saved.correct and saved.answer == "incorrect"
        assert send(client, skill, "start-exam", previous=0).status_code == 409
        send(client, skill, "practice", key=first.key, answer=first.answers[0], previous=revision)
        practice_all(client, module)
        assert send(client, skill, "answer", number=1, key=module.exam[0].key, answer="x").status_code == 409

        def start(_):
            return send(client, skill, "start-exam", previous=0).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert list(pool.map(start, range(2))) == [200, 200]
        q = module.exam[0]
        assert send(client, skill, "answer", number=1, key=q.key, answer="wrong",
                    score=100, status="MASTERED").status_code == 422
        assert send(client, skill, "answer", number=1, key=module.exam[-1].key, answer="wrong").status_code == 409
        assert send(client, skill, "answer", number=1, key=q.key, answer="wrong").status_code == 200
        assert send(client, skill, "answer", number=1, key=q.key, answer=q.answers[0]).status_code == 409
    with TestClient(create_app(settings)) as client:
        assert "вопрос 2 из 5" in client.get("/academy/" + skill).text
        with Session(client.app.state.engine) as db:
            attempt = db.scalars(select(ExamAttempt)).one()
            assert attempt.score is None and len(attempt.answers) == 1
            progress = db.scalars(select(UserLessonProgress)).one()
            assert progress.best_score is None and progress.status == "IN_PROGRESS"


def test_foundation_database_upgrade(settings):
    # Recreate the three original tables with legacy data and fixed IDs.
    with sqlite3.connect(settings.database_path) as db:
        db.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY, handle TEXT UNIQUE, display_name TEXT);
        CREATE TABLE lessons (id INTEGER PRIMARY KEY, slug TEXT UNIQUE, title TEXT, summary TEXT);
        CREATE TABLE user_lesson_progress (user_id INTEGER REFERENCES users(id),
            lesson_id INTEGER REFERENCES lessons(id), completion_percent INTEGER,
            PRIMARY KEY(user_id,lesson_id));
        CREATE TABLE missions (id INTEGER PRIMARY KEY, slug TEXT UNIQUE, title TEXT,
            summary TEXT, required_lesson_id INTEGER REFERENCES lessons(id));
        INSERT INTO users VALUES (7,'demo','Old profile');
        INSERT INTO lessons VALUES (9,'asking-about-the-past','Old lesson','Legacy');
        INSERT INTO user_lesson_progress VALUES (7,9,40);
        INSERT INTO missions VALUES (5,'the-night-call','The Night Call','Legacy',9);
        """)
    for _ in range(2):
        with TestClient(create_app(settings)) as client, Session(client.app.state.engine) as db:
            assert db.get(UserLessonProgress, (7, 9)).completion_percent == 40
            assert db.get(Mission, 5).required_lesson.slug == "question_formation"
            assert db.scalar(select(func.count()).select_from(Lesson)) == 4
            assert "Old profile" in client.get("/").text
            assert "Изучено модулей: 0 из 3" in client.get("/").text

