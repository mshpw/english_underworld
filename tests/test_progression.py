import sqlite3

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.data.academy import MODULES
from app.data.progression import MISSIONS, MissionDefinition, Requirement
from app.database.models import (
    CommunicationObservation, Conversation, DiscoveredClue, ExperienceAward, Lesson, Message, Mission,
    NPCRelationship, ReputationChange, SkillEvidence, StoryCondition, User, UserLessonProgress,
    StoryTurn, UserMissionProgress,
)
from app.main import create_app
from app.schemas.progression import VerifiedSkillUse
from app.services.progression import Progression, complete_mission, record_verified_use, start_mission
from test_academy import practice_all, take_exam

SLUG = "the_night_call"
DOSSIER = "/story/" + SLUG


@pytest.fixture
def settings(tmp_path):
    return Settings(database_path=tmp_path / "progression.sqlite3")


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def learn(db, user_id, level="LEARNED"):
    for lesson in db.scalars(select(Lesson).where(Lesson.slug.in_(MODULES))):
        db.add(UserLessonProgress(user_id=user_id, lesson_id=lesson.id, status=level, completion_percent=100))
    db.flush()


def test_academy_unlocks_dossier_and_credits_once(settings):
    with TestClient(create_app(settings)) as client:
        for index, module in enumerate(MODULES.values()):
            story = client.get("/story").text
            assert story.count("<strong>Требуется</strong>") == 3 - index
            assert story.count("<strong>Выполнено</strong>") == index
            assert f"/academy/{module.skill}" in story
            denied = client.get(DOSSIER, params={"status": "AVAILABLE", "xp": 300})
            assert denied.status_code == 403 and module.title.split(":")[0] in denied.text
            assert client.post(DOSSIER, json={"status": "completed"}).status_code == 405
            practice_all(client, module)
            if index == 0:
                take_exam(client, module, 1, 3)
                assert "<dd>0 XP</dd>" in client.get("/").text
                take_exam(client, module, 2, 4)
                take_exam(client, module, 3, 5)
            else:
                take_exam(client, module, 1, 4)
            assert f"<dd>{100 * (index + 1)} XP</dd>" in client.get("/").text
        assert client.get("/story/missing").status_code == 404
        assert client.get(DOSSIER).status_code == 200
        assert "Открыть досье миссии" in client.get("/").text
    with TestClient(create_app(settings)) as client, Session(client.app.state.engine) as db:
        assert client.get(DOSSIER).status_code == 200
        assert client.get("/story").text.count("<strong>Выполнено</strong>") == 3
        assert "<dd>300 XP</dd>" in client.get("/").text
        assert count(db, ExperienceAward) == 3
        assert all(row.status == "LEARNED" for row in db.scalars(select(UserLessonProgress)))
        for model in (SkillEvidence, UserMissionProgress, ReputationChange, NPCRelationship, CommunicationObservation):
            assert count(db, model) == 0


def test_combined_requirements_and_confirmed_evidence(settings, monkeypatch):
    followup = "archive_visit"
    rule = MissionDefinition("Archive", "Find the record", (
        Requirement("skill", "past_simple", "MASTERED"), Requirement("mission", SLUG),
        Requirement("condition", "archive_open", label="Архив открыт"),
    ))
    monkeypatch.setitem(MISSIONS, followup, rule)
    practice = "verified_fixture"
    monkeypatch.setitem(MISSIONS, practice, MissionDefinition("Fixture", "Practice", ()))
    with TestClient(create_app(settings)) as client, Session(client.app.state.engine) as db:
        user = db.scalars(select(User)).one()
        learn(db, user.id)
        start_mission(db, user.id, SLUG, "call")
        start_mission(db, user.id, SLUG, "call")
        progression = Progression(db, user.id)
        assert progression.access(SLUG).status == "IN_PROGRESS"
        assert progression.dashboard()["next_mission"].mission.slug == SLUG
        assert len(progression.access(followup).missing) == 3
        complete_mission(db, user.id, SLUG)
        complete_mission(db, user.id, SLUG)
        assert Progression(db, user.id).access(SLUG).status == "COMPLETED"
        assert {s.status for s in user.lesson_progress} == {"LEARNED"}
        assert Progression(db, user.id).dashboard()["xp"] == 250
        mission = progression.catalog[SLUG]
        conversation = Conversation(user=user, mission=mission, npc_key="witness")
        def witnessed(revision, line, fact, session=conversation):
            player = Message(conversation=session, role="player", body=line)
            npc = Message(conversation=session, role="npc", body="That's right.")
            db.add_all([player, npc])
            db.flush()
            db.add(StoryTurn(conversation_id=session.id, revision=revision, player_message_id=player.id,
                             practice_context=["past_simple"], hint_used=False))
            db.add(DiscoveredClue(conversation_id=session.id, source_message_id=npc.id, fact_id=fact,
                                  title=fact, description=fact))
            return player, npc

        first, npc = witnessed(0, "He left.", "departure")
        second, _ = witnessed(1, "She called.", "phone_call")
        # A rephrased punctuation mark and a new topic do not make a new use.
        repeat, _ = witnessed(2, "He left!", "other_lead")
        start_mission(db, user.id, practice, "call")
        next_conversation = Conversation(user=user, mission=progression.catalog[practice], npc_key="witness")
        third, _ = witnessed(0, "They met at the station.", "meeting", next_conversation)
        outsider = User(handle="outsider", display_name="Other")
        db.add(outsider)
        db.flush()

        def evidence(msg):
            return VerifiedSkillUse(message_id=msg.id, skill="past_simple", observation="Described a past event",
                                    evaluator_version="fixture-v1")

        with pytest.raises(ValueError):
            record_verified_use(db, outsider.id, evidence(first))
        with pytest.raises(ValueError):
            record_verified_use(db, user.id, evidence(npc))
        record_verified_use(db, user.id, evidence(first))
        record_verified_use(db, user.id, evidence(first))
        assert count(db, SkillEvidence) == 1
        assert len(Progression(db, user.id).access(followup).missing) == 2
        record_verified_use(db, user.id, evidence(second))
        record_verified_use(db, user.id, evidence(second))
        record_verified_use(db, user.id, evidence(repeat))
        assert len(Progression(db, user.id).access(followup).missing) == 2
        record_verified_use(db, user.id, evidence(third))
        assert [c.label for c in Progression(db, user.id).access(followup).missing] == ["Архив открыт"]
        db.add(StoryCondition(user_id=user.id, key="archive_open"))
        db.commit()
        assert client.get("/story/" + followup).status_code == 200
        assert Progression(db, user.id).dashboard()["xp"] == 400
        assert count(db, SkillEvidence) == 3
        assert Progression(db, outsider.id).dashboard()["xp"] == 0
        assert Progression(db, outsider.id).access(SLUG).status == "LOCKED"


def test_incomplete_requirements_override_saved_scene(settings):
    with TestClient(create_app(settings)) as client, Session(client.app.state.engine) as db:
        mission = db.scalars(select(Mission)).one()
        user = db.scalars(select(User)).one()
        db.add(UserMissionProgress(user=user, mission=mission, scene_key="legacy", status="in_progress"))
        db.commit()
        assert client.get(DOSSIER).status_code == 403
        assert db.get(UserMissionProgress, (user.id, mission.id)).scene_key == "legacy"


def test_old_mission_id_links_and_earned_xp_survive_upgrade(settings):
    with sqlite3.connect(settings.database_path) as db:
        db.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY, handle TEXT UNIQUE, display_name TEXT);
        CREATE TABLE lessons (id INTEGER PRIMARY KEY, slug TEXT UNIQUE, title TEXT, summary TEXT);
        CREATE TABLE missions (id INTEGER PRIMARY KEY, slug TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
            summary TEXT NOT NULL, required_lesson_id INTEGER NOT NULL REFERENCES lessons(id));
        CREATE TABLE conversations (id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id),
            mission_id INTEGER REFERENCES missions(id), npc_key TEXT);
        CREATE TABLE user_lesson_progress (user_id INTEGER REFERENCES users(id), lesson_id INTEGER
            REFERENCES lessons(id), completion_percent INTEGER, status TEXT, PRIMARY KEY(user_id,lesson_id));
        CREATE TABLE user_mission_progress (user_id INTEGER REFERENCES users(id), mission_id INTEGER
            REFERENCES missions(id), status TEXT, scene_key TEXT, PRIMARY KEY(user_id,mission_id));
        INSERT INTO users VALUES (8,'demo','Old profile');
        INSERT INTO lessons VALUES (9,'question_formation','Questions','');
        INSERT INTO missions VALUES (12,'the-night-call','The Night Call','',9);
        INSERT INTO conversations VALUES (14,8,12,'caller');
        INSERT INTO user_lesson_progress VALUES (8,9,100,'LEARNED');
        INSERT INTO user_mission_progress VALUES (8,12,'completed','old-ending');
        """)
    for _ in range(2):
        with TestClient(create_app(settings)) as client, Session(client.app.state.engine) as db:
            assert db.get(Mission, 12).slug == SLUG
            assert db.get(Conversation, 14).mission_id == 12
            assert db.get(UserMissionProgress, (8, 12)).scene_key == "old-ending"
            assert count(db, Mission) == 1
            assert count(db, ExperienceAward) == 2
            assert "<dd>350 XP</dd>" in client.get("/").text

