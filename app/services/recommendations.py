from dataclasses import dataclass

from app.data.academy import MODULES
from app.services.evaluation_rules import ERROR_LABELS


@dataclass(frozen=True)
class Action:
    label: str
    reason: str
    route: str
    params: dict


PRIORITIES = ("resume_case", "analyze", "revisit_topic", "resume_lesson", "unlock", "begin_case", "practice")


def next_action(data, mode):
    candidates = {}
    finished = set()
    for mission in data["missions"]:
        slug = mission.mission.slug
        run = data["runs"].get(mission.mission.id)
        if mission.status == "IN_PROGRESS" and run and not run.outcome:
            candidates.setdefault("resume_case", Action("Продолжить разговор", "Расследование осталось открытым.",
                                                        "investigation", {"slug": slug}))
        if mission.status == "COMPLETED" and run and run.outcome:
            finished.add(slug)
            has_report = any(r.conversation_id == run.conversation_id and r.mode in ("openai", mode)
                             for r in data["reports"])
            if not has_report:
                candidates.setdefault("analyze", Action("Открыть досье для анализа", "Расследование завершено. Реплики готовы к разбору.",
                                                        "case_report", {"cid": run.conversation_id}))
        if mission.status == "LOCKED":
            for check in mission.missing:
                if check.rule.kind == "skill" and check.rule.key in MODULES and check.rule.minimum == "LEARNED":
                    skill = check.rule.key
                    candidates.setdefault("unlock", Action("Изучить · " + MODULES[skill].title,
                                          "Этот зачёт нужен для открытия " + mission.mission.title + ".", "study", {"skill": skill}))
        if mission.status == "AVAILABLE":
            candidates.setdefault("begin_case", Action("Открыть досье миссии", "Все условия доступа выполнены.",
                                                       "dossier", {"slug": slug}))
    if data["language"]["repeat"]:
        n, skill, category = data["language"]["repeat"][0]
        candidates["revisit_topic"] = Action("Повторить · " + MODULES[skill].title,
            f"{ERROR_LABELS[category]}: существенная ошибка отмечена в {n} разных репликах.", "study", {"skill": skill})
    for skill in MODULES:
        if data["skills"].get(skill) == "IN_PROGRESS":
            candidates["resume_lesson"] = Action("Продолжить · " + MODULES[skill].title, "В модуле осталась незавершённая практика или тест.",
                                                 "study", {"skill": skill})
            break
    complete = bool(data["missions"]) and len(finished) == len(data["missions"]) and data["learned"] == len(MODULES)
    reason = "Доступные уроки и расследования пройдены. " if complete else ""
    if data["vocabulary"]["pending"]:
        candidates["practice"] = Action("Повторить слова", reason + "В словаре есть карточки для повторения.", "practice_words", {})
    fallback = Action("Повторить материал Academy", reason + "Можно снова открыть теорию и упражнения.", "academy", {})
    return next((candidates[p] for p in PRIORITIES if p in candidates), fallback)
