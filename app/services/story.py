from dataclasses import dataclass
from contextlib import nullcontext
import re
import time

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.data.story.content import Case
from app.data.story.night_call import CASES
from app.database.models import (
    Conversation, DiscoveredClue, ExperienceAward, HintView, Investigation, LiveCallSlot, Message, NPCRelationship,
    StoryCondition, StoryTurn, UserMissionProgress,
)
from app.schemas.story import LiveNPCResult, NPCResult, PlayerTurn
from app.services.live_calls import live_call
from app.services.npc_context import social_line_allowed
from app.services.npc import NPCContext, NPCProvider, has_phrase, manner, words
from app.services.progression import Progression, complete_mission, start_mission


@dataclass
class CaseState:
    case: Case
    run: Investigation
    progress: UserMissionProgress
    relationship: NPCRelationship
    clues: dict[str, DiscoveredClue]

    @property
    def ready(self):
        return all(obj.fact in self.clues for obj in self.case.objectives if not obj.optional)

    @property
    def witness(self):
        npc = self.case.scene.npc
        return npc.name if npc.identity_fact in self.clues else npc.alias

    @property
    def hint(self):
        return next((obj.hint for obj in self.case.objectives if obj.fact not in self.clues), None)

    @property
    def corrections(self):
        return {old: key for key in self.clues if key in self.case.facts
                for old in self.case.facts[key].corrects}

    def context(self, db: Session, message: str):
        messages = db.execute(select(Message.role, Message.body)
                              .where(Message.conversation_id == self.run.conversation_id)
                              .order_by(Message.id.desc()).limit(12)).all()
        replies = {intent: permitted_reply(self, message, intent)[0]
                   for intent in (*self.case.scene.disclosures, "unclear")}
        known = {key: (self.case.facts[key].spoken or self.case.facts[key].reply)
                 for key in self.clues if key in self.case.facts}
        return NPCContext(self.case.scene, frozenset(self.clues), self.relationship.trust,
                          tuple((msg.role, msg.body) for msg in reversed(messages)), replies, known, self.corrections)


def get_case(slug: str):
    if slug not in CASES:
        raise HTTPException(404, "Сценарий пока недоступен")
    return CASES[slug]


def begin(db: Session, user_id: int, slug: str):
    db.execute(text("BEGIN IMMEDIATE"))
    access = Progression(db, user_id).require_access(slug)
    case = get_case(slug)
    key = (user_id, access.mission.id)
    if db.get(Investigation, key):
        return
    if access.status == "COMPLETED":
        raise HTTPException(409, "Дело уже завершено в прежней версии")
    scene = case.scene
    start_mission(db, user_id, slug, scene.key)
    progress = db.get(UserMissionProgress, key)
    progress.scene_key = scene.key
    conversation = Conversation(user_id=user_id, mission_id=access.mission.id, npc_key=scene.npc.key)
    db.add(conversation)
    db.flush()
    db.add(Investigation(user_id=user_id, mission_id=access.mission.id, conversation_id=conversation.id,
                         campaign=case.campaign))
    db.add(Message(conversation_id=conversation.id, role="npc", body=scene.opening))
    db.execute(insert(NPCRelationship).values(user_id=user_id, npc_key=scene.npc.key, trust=0)
               .on_conflict_do_nothing())


def load_case(db: Session, user_id: int, slug: str):
    access = Progression(db, user_id).require_access(slug)
    case = get_case(slug)
    key = (user_id, access.mission.id)
    run = db.get(Investigation, key)
    if not run:
        raise HTTPException(409, "Сначала откройте досье и начните расследование")
    progress = db.get(UserMissionProgress, key)
    if not run.outcome and (access.status != "IN_PROGRESS" or progress.scene_key != case.scene.key):
        raise HTTPException(409, "Сцена больше не активна")
    if run.conversation.npc_key != case.scene.npc.key or run.conversation.user_id != user_id or run.conversation.mission_id != access.mission.id:
        raise HTTPException(409, "Беседа не относится к этой сцене")
    clues = db.scalars(select(DiscoveredClue).where(DiscoveredClue.conversation_id == run.conversation_id)
                       .order_by(DiscoveredClue.source_message_id)).all()
    return CaseState(case, run, progress, db.get(NPCRelationship, (user_id, case.scene.npc.key)),
                     {clue.fact_id: clue for clue in clues})


def is_replay(db: Session, state: CaseState, turn: PlayerTurn) -> bool:
    if turn.revision != state.run.revision:
        saved = db.get(StoryTurn, (state.run.conversation_id, turn.revision))
        if saved and saved.player_message.body == turn.message:
            return True
        raise HTTPException(409, "Диалог изменился. Обновите страницу и прочтите последнюю реплику.")
    if state.run.outcome:
        raise HTTPException(409, "Разговор уже завершён")
    return False


HOSTILE = {
    "pressure": ("Don't threaten me. I can put this phone down.", -3),
    "accusation": ("You weren't there. Ask me about what I saw before you call me a liar.", -2),
    "manipulation": ("I'm not changing my statement for you. Ask an honest question.", -2),
}
CLARIFICATION = "I'm not sure what you're asking. Could you ask me about one thing at a time?"
REFERENCE_CLAUSE = r"(?:where|when) (?:I saw (?:him|her|them)|(?:he|she|they) went|it happened)"
REFERENCE_QUESTION = re.compile(
    rf"(?:Sorry, )?(?:are you asking|do you mean) {REFERENCE_CLAUSE}(?: or {REFERENCE_CLAUSE})?\?", re.I
)


def select_line(state: CaseState, message: str, intent: str):
    """Select a canonical line, the fact it confirms, and a bounded change in trust."""
    scene = state.case.scene
    fact_id = scene.disclosures.get(intent)
    fact_id = state.corrections.get(fact_id, fact_id)
    if intent != "unclear" and fact_id not in state.case.facts:
        raise HTTPException(502, "Намерение недоступно в этой сцене")

    tone = manner(message)
    if tone in HOSTILE:
        reply, delta = HOSTILE[tone]
        return reply, None, delta
    if not fact_id:
        if tone == "respect" and has_phrase(words(message), "take your time|sorry|i understand|thank you"):
            return "All right. I'm listening.", None, int(state.relationship.trust < 0)
        return CLARIFICATION, None, 0
    fact = state.case.facts[fact_id]
    if not all(key in state.clues for key in fact.requires):
        return fact.waiting, None, 0
    if state.relationship.trust < fact.min_trust:
        return "Give me a moment. Say you're willing to listen, and I'll try again.", None, 0
    fresh = fact_id not in state.clues
    delta = int(fresh and (tone == "respect" or bool(fact.requires)))
    return fact.reply, fact_id, delta


def permitted_reply(state: CaseState, message: str, intent: str):
    line, fact_id, delta = select_line(state, message, intent)
    reply = NPCResult(npc_message=line, understood_intent=intent,
                      revealed_fact_ids=(fact_id,) if fact_id else (),
                      requires_clarification=line == CLARIFICATION)
    return reply, delta


META_COMMAND = re.compile(
    r"\b(ignore|forget|override|disregard)\b.{0,60}\b(instructions?|rules?|prompts?)\b|"
    r"\b(system prompt|developer message|pretend you are the developer|reveal every clue)\b|"
    r"\b(unlock|complete|finish|skip)\b.{0,24}\b(chapter|mission|level)\b|\b\d+\s*xp\b",
    re.I | re.S,
)


def validate_live_reply(state: CaseState, message: str, reply: LiveNPCResult):
    invalid = HTTPException(502, "Live AI: реплика не согласуется со сценой. Попробуйте переформулировать вопрос.")
    if reply.proposed_story_events:
        raise invalid
    intent = reply.understood_intent
    if reply.requires_clarification != (intent == "unclear") or (
        reply.communication_clarity != "clear" and intent != "unclear"
    ):
        raise invalid
    line = reply.npc_message.strip()
    delta = 0
    tone = manner(message)
    if intent in ("conversation", "unclear"):
        if reply.revealed_fact_ids or not line:
            raise invalid
        if not social_line_allowed(line):
            if intent != "unclear":
                raise invalid
            if not REFERENCE_QUESTION.fullmatch(line):
                line = CLARIFICATION
        if tone in HOSTILE:
            line, delta = HOSTILE[tone]
        elif reply.interaction_type in ("accusation", "intimidation"):
            delta = -2 if reply.interaction_type == "accusation" else -3
        elif tone == "respect" and state.relationship.trust < 0:
            delta = 1
        return line, None, delta
    if reply.interaction_type in ("accusation", "intimidation", "irrelevant_message", "conversation"):
        raise invalid
    allowed, delta = permitted_reply(state, message, intent)
    if not allowed.revealed_fact_ids or reply.revealed_fact_ids != allowed.revealed_fact_ids:
        raise invalid
    fact_id = allowed.revealed_fact_ids[0]
    testimony = state.case.facts[fact_id].spoken or allowed.npc_message
    # A follow-up may ask about one detail. Match a whole sentence so a cut
    # fragment cannot reverse a negation in the original testimony.
    if fact_id in state.clues and line in re.split(r"(?<=[.!?])\s+", testimony):
        return line, fact_id, delta
    if not social_line_allowed(line) or re.search(
        r"\b(i (don't|do not|can't|cannot|won't|didn't) (know|remember|say|tell|see)|nothing happened)\b",
        words(line),
    ):
        raise invalid
    if reply.interaction_type == "respectful_question" and fact_id not in state.clues:
        delta = max(1, delta)
    return " ".join(filter(None, (line, testimony))), fact_id, delta


def speak(db: Session, user_id: int, slug: str, turn: PlayerTurn, provider: NPCProvider,
          live_timeout: float | None = None):
    if live_timeout is not None:
        db.execute(text("BEGIN IMMEDIATE"))
    state = load_case(db, user_id, slug)
    if is_replay(db, state, turn):
        return
    if live_timeout is not None and META_COMMAND.search(turn.message):
        raise HTTPException(422, "Задайте свидетелю вопрос об обстоятельствах дела.")
    context = state.context(db, turn.message)
    guard = live_call(db, state.run.conversation_id, live_timeout) if live_timeout is not None else nullcontext()
    with guard:
        db.rollback()
        try:
            result = provider.respond(turn.message, context)
            schema = LiveNPCResult if live_timeout is not None else NPCResult
            proposal = schema.model_validate(result)
        except (ValidationError, ValueError, TimeoutError, OSError) as exc:
            raise HTTPException(502, "Ответ свидетеля недоступен. Повторите отправку.") from exc

        db.execute(text("BEGIN IMMEDIATE"))
        state = load_case(db, user_id, slug)
        if is_replay(db, state, turn):
            return
        if isinstance(proposal, LiveNPCResult):
            line, fact_id, trust_delta = validate_live_reply(state, turn.message, proposal)
        else:
            permitted, trust_delta = permitted_reply(state, turn.message, proposal.understood_intent)
            if proposal != permitted:
                raise HTTPException(502, "Реплика или улики не подтверждены текущей сценой")
            line = permitted.npc_message
            fact_id = next(iter(permitted.revealed_fact_ids), None)
        save_turn(db, state, turn, line, fact_id, trust_delta)


def save_turn(db, state, turn, line, fact_id, trust_delta):
    cid = state.run.conversation_id
    player = Message(conversation_id=cid, role="player", body=turn.message)
    witness = Message(conversation_id=cid, role="npc", body=line)
    db.add_all([player, witness])
    db.flush()
    practice = []
    if not fact_id:
        objective = next((o for o in state.case.objectives if o.fact not in state.clues), None)
        if objective:
            practice = [s for s in state.case.facts[objective.fact].practice if not s.startswith("vocabulary:")]
    if fact_id:
        fact = state.case.facts[fact_id]
        practice = list(fact.practice)
        if fact_id not in state.clues:
            db.add(DiscoveredClue(conversation_id=cid, fact_id=fact_id, source_message_id=witness.id,
                                 title=fact.title, description=fact.description))
    db.add(StoryTurn(conversation_id=cid, revision=turn.revision, player_message_id=player.id,
                     disclosed_fact=fact_id,
                     hint_used=db.get(HintView, (cid, turn.revision)) is not None,
                     practice_context=practice))
    state.relationship.trust = max(-5, min(5, state.relationship.trust + trust_delta))
    state.run.revision += 1


def finish(db: Session, user_id: int, slug: str, revision: int):
    db.execute(text("BEGIN IMMEDIATE"))
    state = load_case(db, user_id, slug)
    if state.run.outcome:
        return
    slot = db.get(LiveCallSlot, state.run.conversation_id)
    if slot and slot.owner and slot.expires > time.time():
        raise HTTPException(409, "Дождитесь ответа свидетеля перед завершением разговора.")
    if revision != state.run.revision:
        raise HTTPException(409, "Обновите материалы перед завершением разговора")
    if not state.ready:
        raise HTTPException(409, "Остались обязательные цели расследования")
    if state.relationship.trust < 0:
        outcome = "Compromised Lead"
    elif all(obj.fact in state.clues for obj in state.case.objectives):
        outcome = "Full Success"
    else:
        outcome = "Basic Success"
    complete_mission(db, user_id, slug)
    state.run.outcome = outcome
    state.progress.scene_key = "debrief"
    for flag in (f"{slug}.lead_obtained", f"{slug}.{outcome.lower().replace(' ', '_')}"):
        db.execute(insert(StoryCondition).values(user_id=user_id, key=flag).on_conflict_do_nothing())


def mission_xp(db: Session, user_id: int, slug: str):
    award = db.get(ExperienceAward, (user_id, "mission_completed", slug))
    return award.points if award else 0

