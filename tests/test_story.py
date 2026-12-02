from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.data.academy import MODULES
from app.database.models import (
    CommunicationObservation, Conversation, DiscoveredClue, ExperienceAward, Investigation, Message,
    NPCRelationship, SkillEvidence, StoryCondition, StoryTurn, User, UserLessonProgress, UserMissionProgress,
    VocabularyEvidence,
)
from app.main import create_app
from app.routes.story import npc_provider
from app.schemas.story import NPCResult
from app.schemas.progression import VerifiedSkillUse
from app.services.progression import record_verified_use
from app.services.npc import MockNPCProvider
from test_academy import practice_all, take_exam
from test_progression import learn

BASE = "/story/the_night_call"
CORE = ("Who are you?", "Where you saw him?", "What time was it?", "What happened?", "Where should I look next?")
EXTRA = ("Why were you there?", "Did he speak to someone?", "What did the car look like?",
         "How did you know the time?", "You said you were passing. How could you see the clock?",
         "Why don't you trust the police?")


@pytest.fixture
def settings(tmp_path):
    return Settings(database_path=tmp_path / "call.sqlite3")


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as browser:
        with Session(browser.app.state.engine) as db:
            learn(db, db.scalars(select(User)).one().id)
            db.commit()
        yield browser


def say(client, revision, message):
    return client.post(BASE + "/message", data={"revision": revision, "message": message})


def end(client, revision):
    return client.post(BASE + "/finish", data={"revision": revision})


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def start(client):
    response = client.post(BASE + "/begin")
    assert response.status_code == 200 and "Is this Miller" in response.text
    return response


def test_locked_start_and_end_to_end(settings):
    with TestClient(create_app(settings)) as client:
        for response in (client.post(BASE + "/begin"), client.get(BASE + "/scene"),
                         say(client, 0, "Who are you?"), end(client, 0)):
            assert response.status_code == 403
        for module in MODULES.values():
            practice_all(client, module)
            take_exam(client, module, 1, 4)
        assert "Ответить на звонок" in client.get(BASE).text
        opening = start(client)
        for hidden in ("Daniel Brooks", "Blackwater", "11:30", "half past eleven", "old railway station", "dark sedan"):
            assert hidden not in opening.text
        assert end(client, 0).status_code == 409
        for revision, message in enumerate(CORE[:3]):
            assert say(client, revision, message).status_code == 200
    with TestClient(create_app(settings)) as client:
        resume = start(client)
        assert "Brooks. Daniel Brooks." in resume.text and CORE[2] in resume.text
        assert "Продолжить разговор" in client.get(BASE).text
        for revision, message in enumerate(CORE[3:], 3):
            assert say(client, revision, message).status_code == 200
        assert "Завершить расследование" in client.get(BASE + "/scene").text
        assert "Basic Success" in end(client, 5).text
        assert "Basic Success" in end(client, 5).text
        assert say(client, 5, "What happened?").status_code == 409
    with TestClient(create_app(settings)) as client, Session(client.app.state.engine) as db:
        page = client.get(BASE + "/scene")
        assert "Basic Success" in page.text and "250 XP" in page.text
        assert "Открыть итоги" in client.get(BASE).text
        assert "<dd>550 XP</dd>" in client.get("/").text
        assert count(db, DiscoveredClue) == 5 and count(db, ExperienceAward) == 4
        assert count(db, StoryTurn) == 5 and count(db, Message) == 11
        assert {obj.key for obj in db.scalars(select(StoryCondition))} == {
            "the_night_call.basic_success", "the_night_call.lead_obtained"}
        assert db.scalars(select(UserMissionProgress)).one().scene_key == "debrief"
        assert count(db, SkillEvidence) == count(db, CommunicationObservation) == count(db, VocabularyEvidence) == 0
        assert {row.status for row in db.scalars(select(UserLessonProgress))} == {"LEARNED"}
        tags = {tag for turn in db.scalars(select(StoryTurn)) for tag in turn.practice_context}
        assert {"present_simple", "past_simple", "question_formation", "vocabulary:station"} <= tags


@pytest.mark.parametrize(("extra", "verdict"), [
    (EXTRA, "Full Success"),
    (("You are lying.", "Say what I want.", "Shut up!"), "Compromised Lead"),
])
def test_alternate_endings(client, extra, verdict):
    start(client)
    for revision, message in enumerate(CORE + extra):
        response = say(client, revision, message)
        assert response.status_code == 200
    result = end(client, len(CORE + extra))
    assert verdict in result.text
    assert "Blackwater Garage" in result.text
    with Session(client.app.state.engine) as db:
        assert db.scalars(select(Investigation)).one().outcome == verdict
        assert count(db, DiscoveredClue) == (11 if verdict == "Full Success" else 5)
        assert db.scalars(select(NPCRelationship)).one().trust != 0
        clues = db.scalars(select(DiscoveredClue)).all()
        assert all(c.discovered_at and db.get(Message, c.source_message_id).role == "npc" for c in clues)


def test_understanding_gates_trust_and_request_replay(client):
    start(client)
    start(client)
    assert say(client, 0, "    ").status_code == 422
    assert say(client, 0, "a" * 801).status_code == 422
    for i, message in enumerate(("dark sedan", "Where should I go next?", "Your story doesn't add up.")):
        assert say(client, i, message).status_code == 200
    with Session(client.app.state.engine) as db:
        assert count(db, DiscoveredClue) == 0 and db.scalars(select(NPCRelationship)).one().trust == 0
    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(lambda _: say(client, 3, "Please, where was Miller?"), range(2)))
        assert all(response.status_code == 200 for response in replies)
    assert say(client, 3, "When did you see him?").status_code == 409
    page = say(client, 4, "Where did you see him?")
    assert page.status_code == 200
    assert say(client, 5, "Please shut up! Where was Miller?").status_code == 200
    assert end(client, 6).status_code == 409
    with Session(client.app.state.engine) as db:
        assert count(db, Investigation) == count(db, Conversation) == count(db, DiscoveredClue) == 1
        assert count(db, StoryTurn) == 6 and count(db, Message) == 13
        assert db.scalars(select(NPCRelationship)).one().trust == -2


@pytest.mark.parametrize("reply", [
    {"understood_intent": "location", "revealed_fact_ids": ["new_suspect"]},
    {"understood_intent": "location", "revealed_fact_ids": ["blackwater_garage"]},
    {"understood_intent": "lead", "revealed_fact_ids": ["blackwater_garage"], "xp": 999},
    {"understood_intent": "unclear", "requires_clarification": True, "revealed_fact_ids": ["approximate_time"]},
    {"understood_intent": "location", "revealed_fact_ids": ["station_location"],
     "npc_message": "I saw him at the airport."},
    {"understood_intent": "lead", "revealed_fact_ids": ["blackwater_garage"]},
])
def test_provider_never_controls_state(client, reply):
    class BadProvider:
        def respond(self, message, context):
            return {"npc_message": context.allowed_replies["location"].npc_message, **reply}

    client.app.dependency_overrides[npc_provider] = BadProvider
    start(client)
    assert say(client, 0, "Where was Miller?").status_code == 502
    with Session(client.app.state.engine) as db:
        assert count(db, StoryTurn) == count(db, DiscoveredClue) == 0
        assert count(db, Message) == 1
    del client.app.dependency_overrides[npc_provider]
    assert say(client, 0, "Where was Miller?").status_code == 200


def test_mock_contract_and_scope(client):
    class InspectProvider(MockNPCProvider):
        def respond(self, message, context):
            assert context.scene.npc.age == 34 and not context.discovered
            assert len(context.history) == 1 and context.history[0][0] == "npc"
            result = super().respond(message, context)
            assert isinstance(result, NPCResult) and result.understood_intent == "time"
            assert "half past eleven" in result.npc_message
            return result
    client.app.dependency_overrides[npc_provider] = InspectProvider
    start(client)
    assert "half past eleven" in say(client, 0, "When did you see him?").text


def test_vocabulary_requires_a_verified_observation(client):
    start(client)
    assert say(client, 0, "What color was the sedan?").status_code == 200
    with Session(client.app.state.engine) as db:
        turn = db.scalars(select(StoryTurn)).one()
        user = db.scalars(select(User)).one()
        evidence = VerifiedSkillUse(message_id=turn.player_message_id, skill="vocabulary:sedan",
                                    observation="Used sedan to request a vehicle description", evaluator_version="test")
        with pytest.raises(ValueError):
            record_verified_use(db, user.id, evidence.model_copy(update={"skill": "vocabulary:garage"}))
        record_verified_use(db, user.id, evidence)
        record_verified_use(db, user.id, evidence)
        assert count(db, VocabularyEvidence) == 1
        assert count(db, ExperienceAward) == 0
        assert all(row.status == "LEARNED" for row in user.lesson_progress)

