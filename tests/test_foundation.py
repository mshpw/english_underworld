from html.parser import HTMLParser
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.database.models import (
    Base, Conversation, LearningReport, Lesson, Message, Mission, NPCRelationship,
    User, UserLessonProgress, UserMissionProgress, VocabularyItem,
)
from app.main import create_app


@pytest.fixture
def settings(tmp_path):
    return Settings(database_path=tmp_path / "foundation.sqlite3")


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as browser:
        yield browser


def test_startup_creates_schema_and_seed(settings, client):
    assert settings.database_path.is_file()
    engine = client.app.state.engine
    assert set(inspect(engine).get_table_names()) == set(Base.metadata.tables)
    with Session(engine) as db:
        assert db.scalar(text("PRAGMA foreign_keys")) == 1
        user = db.scalars(select(User)).one()
        assert user.handle == "demo"
        assert not user.lesson_progress and not user.mission_progress
        assert not user.vocabulary and not user.reports
        assert db.scalars(select(Mission)).one().required_lesson.slug == "question_formation"


def test_restart_preserves_profile_and_seed(settings):
    for attempt in range(2):
        with TestClient(create_app(settings)) as browser, Session(browser.app.state.engine) as db:
            user = db.scalars(select(User)).one()
            for model, count in ((User, 1), (Lesson, 3), (Mission, 1)):
                assert db.scalar(select(func.count()).select_from(model)) == count
            if attempt == 0:
                user.display_name = "Morgan"
                db.commit()
            assert "Morgan" in browser.get("/").text


class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = set()
        self.current = []
        self.in_nav = False

    def handle_endtag(self, tag):
        if tag == "nav":
            self.in_nav = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "nav":
            self.in_nav = True
        if self.in_nav and tag == "a" and attrs["href"].startswith("http"):
            path = urlsplit(attrs["href"]).path
            self.links.add(path)
            if attrs.get("aria-current") == "page":
                self.current.append(path)


PAGES = {"/": "Рабочий стол", "/academy": "Reconstruct the Events", "/story": "The Night Call",
         "/vocabulary": "Словарь пока пуст", "/learning-report": "Отчётов пока нет"}


@pytest.mark.parametrize("path", PAGES)
def test_pages_and_navigation(client, path):
    response = client.get(path)
    assert response.status_code == 200 and PAGES[path] in response.text
    links = PageLinks()
    links.feed(response.text)
    assert links.links == set(PAGES)
    assert links.current == [path]


def test_static_assets(client):
    for path in ("/static/style.css", "/static/nav.js"):
        assert client.get(path).status_code == 200


def test_relationships_and_personal_views(client):
    with Session(client.app.state.engine) as db:
        user = db.scalars(select(User)).one()
        mission = db.scalars(select(Mission)).one()
        lesson = mission.required_lesson
        other = User(handle="other", display_name="Other")
        conversation = Conversation(user=user, mission=mission, npc_key="witness")
        db.add_all([
            UserLessonProgress(user=user, lesson=lesson, completion_percent=100, status="LEARNED"),
            UserMissionProgress(user=user, mission=mission, status="completed", scene_key="end"),
            NPCRelationship(user=user, npc_key="witness", trust=12),
            Message(conversation=conversation, role="player", body="When?"),
            VocabularyItem(user=user, term="clue", translation="улика"),
            VocabularyItem(user=other, term="foreignword", translation="другая запись"),
            LearningReport(user=user, language_score=72, communication_score=92, feedback="Understood"),
        ])
        db.commit()
        db.expire_all()
        assert user.lesson_progress[0].lesson == mission.required_lesson
        assert mission.progress[0].user == user
        assert user.conversations[0] == mission.conversations[0]
        assert conversation.messages[0].body == "When?"
        assert user.relationships[0].trust == 12
        assert user.reports[0].communication_score == 92
    assert client.get("/").text.count("<dd>1</dd>") == 3
    words = client.get("/vocabulary").text
    assert "clue" in words and "foreignword" not in words
    report = client.get("/learning-report").text
    assert "72/100" in report and "92/100" in report


def test_rejects_duplicate_and_orphan(client):
    with Session(client.app.state.engine) as db:
        user = db.scalars(select(User)).one()
        db.add(VocabularyItem(user=user, term="clue", translation="улика"))
        db.commit()
        db.add(VocabularyItem(user=user, term="Clue", translation="след"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        db.add(Message(conversation_id=999, role="player", body="Hello"))
        with pytest.raises(IntegrityError):
            db.commit()

