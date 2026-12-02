from app.routes.forms import read_form
from app.data.vocabulary import EXAMPLES

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.models import User
from app.database.session import get_session
from app.routes.pages import templates
from app.services.academy import STATUS_LABELS, lesson_state, module_cards
from app.services.profile import current_user
from app.services.progression import skill_opportunities

router = APIRouter(prefix="/academy", default_response_class=HTMLResponse)




@router.get("")
def academy(request: Request, session: Session = Depends(get_session), user: User = Depends(current_user)):
    return templates.TemplateResponse(request, "academy.html",
                                      {"cards": module_cards(session, user.id), "statuses": STATUS_LABELS,
                                       "opportunities": skill_opportunities()})


@router.get("/{skill}")
def study(request: Request, skill: str, section: str = "", session: Session = Depends(get_session),
          user: User = Depends(current_user)):
    state = lesson_state(session, user.id, skill)
    section = section or state.section
    if section == "practice" and not (state.progress and state.progress.material_read):
        section = "theory"
    if section in ("exam", "result"):
        section = state.section
    if section not in ("practice", "theory", "exam", "result"):
        raise HTTPException(404, "Раздел не найден")
    return templates.TemplateResponse(request, "study.html", {
        "module": state.module, "state": state, "section": section, "statuses": STATUS_LABELS, "examples": EXAMPLES[skill],
    })


@router.post("/{skill}/{action}")
def submit(request: Request, skill: str, action: str, form: dict = Depends(read_form),
           session: Session = Depends(get_session), user: User = Depends(current_user)):
    fields = {"begin": set(), "read": set(), "practice": {"key", "answer", "previous"},
              "start-exam": {"previous"}, "answer": {"key", "answer", "number"}}
    if action not in fields:
        raise HTTPException(404)
    if set(form) != fields[action]:
        raise HTTPException(422, "Некорректные поля формы")
    answer = form.get("answer", "").strip()
    if "answer" in form and not 0 < len(answer) <= 400:
        raise HTTPException(422, "Введите ответ длиной до 400 символов")
    try:
        revision = int(form.get("previous", form.get("number", 0)))
    except ValueError as exc:
        raise HTTPException(422, "Некорректный номер попытки") from exc

    # Serialize read/check/write, including submissions from two tabs.
    session.execute(text("BEGIN IMMEDIATE"))
    state = lesson_state(session, user.id, skill)
    target = str(request.url_for("study", skill=skill))
    if action == "begin":
        state.begin()
    elif action == "read":
        state.finish_theory()
        target += "?section=practice"
    elif action == "practice":
        state.practice(form["key"], answer, revision)
        target += "?section=practice#task-" + form["key"]
    elif action == "start-exam":
        state.start_exam(revision)
    else:
        state.answer_exam(revision, form["key"], answer)
    session.commit()
    return RedirectResponse(target, status_code=303)

