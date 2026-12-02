from collections import Counter, defaultdict

from sqlalchemy import select

from app.data.academy import MODULES
from app.data.story.night_call import CASES
from app.database.models import ExperienceAward, Investigation, LearningReport, Lesson, UserLessonProgress
from app.services.academy import dashboard_academy
from app.services.evaluation_rules import ERROR_LABELS, OBJECTIVE_ERRORS
from app.services.progression import Progression
from app.services.vocabulary import totals


def language_profile(reports):
    # A new rubric may re-evaluate the same conversation. Use its newest real assessment once.
    seen_cases, messages, errors = set(), set(), set()
    counts, opportunities = Counter(), Counter()
    category_skills, substantial = defaultdict(Counter), defaultdict(set)
    live = []
    for report in reports:
        if report.mode != "openai" or report.conversation_id in seen_cases or not report.details:
            continue
        analysis = report.details.get("analysis")
        if not analysis:
            continue
        seen_cases.add(report.conversation_id)
        live.append(report)
        ids = set(analysis["analyzed_message_ids"])
        messages.update(ids)
        for skill, review in report.details.get("skill_review", {}).items():
            opportunities[skill] += review["opportunities"]
        for err in analysis["detected_errors"]:
            mid, category, skill = err["message_id"], err["error_category"], err["related_skill_id"]
            key = (mid, category, err["error_fragment"])
            if mid not in ids or err["feedback_type"] not in OBJECTIVE_ERRORS or key in errors:
                continue
            errors.add(key)
            counts[category] += 1
            if skill in MODULES:
                category_skills[category][skill] += 1
                if err["severity"] in ("moderate", "major"):
                    substantial[(skill, category)].add(mid)
    ranked = sorted(((len(ids), skill, cat) for (skill, cat), ids in substantial.items()
                     if len(ids) >= 2 and opportunities[skill] >= 2), key=lambda x: (-x[0], x[1], x[2]))
    categories = [{"label": ERROR_LABELS[cat], "count": n, "skills": list(category_skills[cat]),
                   "rate": round(100 * n / len(messages), 1)} for cat, n in counts.most_common()]
    scored = next((r for r in live if r.language_score is not None), None)
    clarity = next((r.communication_score for r in live if r.communication_score is not None), None)
    comprehension = next((r.details["scores"]["comprehension"] for r in live
                          if r.details.get("scores", {}).get("comprehension") is not None), None)
    trend = None
    if scored and scored.details.get("complete_window") and scored.details.get("model"):
        previous = next((r for r in live if r.id < scored.id and r.language_score is not None
                         and r.conversation.mission_id == scored.conversation.mission_id
                         and r.criteria_version == scored.criteria_version and r.details.get("complete_window")
                         and r.details.get("model") == scored.details["model"]), None)
        if previous:
            trend = scored.language_score - previous.language_score
    return {"messages": len(messages), "errors": len(errors), "categories": categories, "repeat": ranked,
            "score": scored.language_score if scored else None, "clarity": clarity, "comprehension": comprehension,
            "trend": trend, "latest": live[0] if live else None}


def activity(db, uid, reports):
    events = [(date, f"Изучен модуль · {title}") for title, date in db.execute(
        select(Lesson.title, UserLessonProgress.completed_at).join(UserLessonProgress)
        .where(UserLessonProgress.user_id == uid, UserLessonProgress.completed_at.is_not(None))
        .order_by(UserLessonProgress.completed_at.desc()).limit(8))]
    awards = db.scalars(select(ExperienceAward).where(ExperienceAward.user_id == uid,
                        ExperienceAward.event.in_(("skill_mastered", "mission_completed")))
                        .order_by(ExperienceAward.awarded_at.desc()).limit(8))
    for award in awards:
        if award.event == "skill_mastered" and award.target in MODULES:
            label = "Опыт за освоение · " + MODULES[award.target].title
        elif award.event == "mission_completed":
            label = "Опыт за завершение дела · " + award.target.replace("_", " ").title()
        else:
            continue
        events.append((award.awarded_at, label))
    for r in reports[:8]:
        label = "Демонстрационный отчёт" if r.mode == "mock" else "Языковой отчёт"
        events.append((r.created_at, f"{label} · {r.conversation.mission.title}"))
    return sorted(events, key=lambda event: event[0], reverse=True)[:8]


def learning_overview(db, uid):
    progress = Progression(db, uid)
    statuses = [progress.skills.get(s, "NOT_STARTED") for s in MODULES]
    missions = [m for m in progress.missions() if m.mission.slug in CASES]
    runs = {run.mission_id: run for run in db.scalars(select(Investigation).where(Investigation.user_id == uid))}
    reports = db.scalars(select(LearningReport).where(LearningReport.user_id == uid,
                         LearningReport.conversation_id.is_not(None)).order_by(LearningReport.id.desc())).all()
    return {"xp": progress.dashboard()["xp"], "started": sum(s != "NOT_STARTED" for s in statuses),
            "learned": sum(s in ("LEARNED", "MASTERED") for s in statuses), "mastered": statuses.count("MASTERED"),
            "completed": list(progress.story.values()).count("completed"), "skills": progress.skills,
            "academy": dashboard_academy(db, uid), "missions": missions, "runs": runs, "reports": reports,
            "language": language_profile(reports), "vocabulary": totals(db, uid), "history": activity(db, uid, reports)}
