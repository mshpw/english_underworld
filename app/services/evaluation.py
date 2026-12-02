import time
import re
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.data.progression import MISSIONS
from app.data.academy import MODULES
from app.data.story.night_call import CASES
from app.database.models import DiscoveredClue, EvaluationJob, Investigation, LearningReport, Message, StoryTurn
from app.schemas.evaluation import LanguageEvaluationResult
from app.schemas.progression import VerifiedSkillUse
from app.services.evaluation_rules import MAX_TURNS, OBJECTIVE_ERRORS, VERSION, supports_skill, verified_summary
from app.services.progression import Progression, record_verified_use


def finished_case(db, user_id, cid):
    run = db.scalar(select(Investigation).where(Investigation.user_id == user_id, Investigation.conversation_id == cid))
    if not run:
        raise HTTPException(404, "Беседа не найдена.")
    if not run.outcome:
        raise HTTPException(409, "Сначала завершите расследование.")
    return run


def build_batch(db, run):
    cid = run.conversation_id
    slug = run.conversation.mission.slug
    turns = list(reversed(db.scalars(select(StoryTurn).where(StoryTurn.conversation_id == cid)
                          .order_by(StoryTurn.revision.desc()).limit(MAX_TURNS)).all()))
    # Include the witness reply immediately before the first sampled turn.
    messages = list(reversed(db.scalars(select(Message).where(Message.conversation_id == cid)
                             .order_by(Message.id.desc()).limit(2 * len(turns) + 1)).all()))
    positions = {m.id: i for i, m in enumerate(messages)}
    clues = {c.source_message_id: c for c in db.scalars(select(DiscoveredClue)
             .where(DiscoveredClue.conversation_id == cid))}
    case = CASES[slug]
    learned = [k for k, v in Progression(db, run.user_id).skills.items() if k in MODULES and v in ("LEARNED", "MASTERED")]
    rows = []
    for turn in turns:
        i = positions[turn.player_message_id]
        witness = messages[i + 1]
        if messages[i].role != "player" or witness.role != "npc":
            raise ValueError("Invalid turn pairing")
        if not re.search(r"[A-Za-z]{2,}|\b[IiAa]\b", messages[i].body):
            continue
        known = {c.fact_id for mid, c in clues.items() if mid < turn.player_message_id}
        objective = next((o for o in case.objectives if o.fact not in known), None)
        opportunities = set(turn.practice_context).intersection(MODULES)
        if objective:
            opportunities.update(s for s in case.facts[objective.fact].practice if s in MODULES)
        disclosure = case.facts.get(turn.disclosed_fact)
        rows.append({"message_id": turn.player_message_id, "player": messages[i].body, "npc": witness.body,
                     "prior_npc": messages[i-1].body if i > 0 else "", "hint_used": turn.hint_used,
                     "objective": objective.label if objective else None, "opportunities": sorted(opportunities),
                     "goal": disclosure.title if disclosure else (clues[witness.id].title if witness.id in clues else None)})
    return {"mission": run.conversation.mission.title, "task": MISSIONS[slug].summary,
            "required_skills": [r.key for r in MISSIONS[slug].requirements if r.kind == "skill"],
            "learned_skills": learned,
            "studied_vocabulary": sorted({term for k in learned for term, _ in MODULES[k].vocabulary}),
            "total_turns": run.revision, "complete_window": len(turns) == run.revision, "turns": rows}


def report_for(db, cid, mode):
    return db.scalar(select(LearningReport).where(LearningReport.conversation_id == cid, LearningReport.mode == mode,
                                                  LearningReport.criteria_version == VERSION))


def evaluate_case(db: Session, user_id, cid, settings, provider):
    db.execute(text("BEGIN IMMEDIATE"))
    run = finished_case(db, user_id, cid)
    mode = settings.evaluator_provider
    saved = report_for(db, cid, mode)
    if saved:
        return saved.id
    now = time.time()
    job = db.get(EvaluationJob, cid)
    if job and job.expires > now:
        raise HTTPException(409, "Разбор уже идёт. Откройте досье после его завершения.")
    owner = uuid4().hex
    if not job:
        job = EvaluationJob(conversation_id=cid)
        db.add(job)
    job.owner, job.expires = owner, now + 4 * settings.evaluator_timeout + 15
    batch = build_batch(db, run)
    db.commit()
    release = delete(EvaluationJob).where(EvaluationJob.conversation_id == cid, EvaluationJob.owner == owner)
    try:
        raw = provider.evaluate(batch)
        result = LanguageEvaluationResult.model_validate(raw.model_dump() if isinstance(raw, LanguageEvaluationResult) else raw)
        summary = verified_summary(result, batch)
        db.execute(text("BEGIN IMMEDIATE"))
        if db.execute(release).rowcount != 1:
            raise HTTPException(409, "Запрос устарел. Откройте досье заново.")
        details = {**summary, "analysis": result.model_dump(), "total_turns": batch["total_turns"],
                   "complete_window": batch["complete_window"], "model": settings.evaluator_model if mode == "openai" else None,
                   "mastered": [], "skill_review": {}}
        report = LearningReport(user_id=user_id, conversation_id=cid, mode=mode, criteria_version=VERSION,
                                feedback=result.overall_feedback_ru, language_score=summary["language_score"],
                                communication_score=summary["scores"]["clarity"], details=details)
        db.add(report)
        db.flush()
        before = Progression(db, user_id).skills
        turns = {t["message_id"]: t for t in batch["turns"]}
        conflicts = {(e.message_id, e.related_skill_id) for e in result.detected_errors
                     if e.feedback_type in OBJECTIVE_ERRORS}
        for use in result.skill_evidence:
            turn = turns[use.message_id]
            if (mode == "openai" and batch["complete_window"] and use.use == "correct"
                    and use.skill in turn["opportunities"] and supports_skill(use.skill, use.quote)
                    and (use.message_id, use.skill) not in conflicts):
                record_verified_use(db, user_id, VerifiedSkillUse(message_id=use.message_id, skill=use.skill,
                                    observation=use.explanation_ru, evaluator_version=VERSION))
        after = Progression(db, user_id).skills
        review = {}
        for skill in batch["learned_skills"]:
            uses = [u for u in result.skill_evidence if u.skill == skill]
            review[skill] = {"opportunities": sum(skill in t["opportunities"] for t in turns.values()),
                             "correct": [u.message_id for u in uses if u.use == "correct"],
                             "assisted": [u.message_id for u in uses if turns[u.message_id]["hint_used"] is True],
                             "unknown_help": [u.message_id for u in uses if turns[u.message_id]["hint_used"] is None],
                             "goals": [u.message_id for u in uses if turns[u.message_id]["goal"]]}
        report.details = {**details, "skill_review": review,
                          "mastered": [s for s in before if before[s] != after[s] and after[s] == "MASTERED"]}
        report_id = report.id
        db.commit()
        return report_id
    except Exception as exc:
        db.rollback()
        db.execute(release)
        db.commit()
        if isinstance(exc, (ValueError, KeyError, TypeError)):
            raise HTTPException(502, "Не удалось подтвердить данные разбора. Можно повторить анализ.") from None
        raise
