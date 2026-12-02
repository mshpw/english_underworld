from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from sqlalchemy import text
from sqlalchemy.dialects.sqlite import insert
from app.database.models import HintView, User
from app.database.session import get_session
from app.routes.forms import read_form
from app.routes.pages import templates
from app.schemas.story import PlayerTurn
from app.services import story
from app.services.npc import NPCProvider
from app.services.profile import current_user

router = APIRouter(prefix="/story/{slug}")


def npc_provider(request: Request) -> NPCProvider:
    return request.app.state.npc


def back_to_scene(request: Request, slug: str):
    return RedirectResponse(request.url_for("investigation", slug=slug), status_code=303)


@router.post("/begin")
def begin_call(request: Request, slug: str, db: Session = Depends(get_session), user: User = Depends(current_user)):
    story.begin(db, user.id, slug)
    db.commit()
    return back_to_scene(request, slug)


@router.get("/scene")
def investigation(request: Request, slug: str, db: Session = Depends(get_session), user: User = Depends(current_user)):
    state = story.load_case(db, user.id, slug)
    return templates.TemplateResponse(request, "investigation.html", {
        "state": state, "title": state.progress.mission.title, "slug": slug,
        "provider_mode": request.app.state.settings.llm_provider,
        "hint_seen": db.get(HintView, (state.run.conversation_id, state.run.revision)) is not None,
        "key_missing": request.app.state.settings.llm_provider == "openai" and request.app.state.npc.client is None,
        "xp": story.mission_xp(db, user.id, slug) if state.run.outcome else 0,
    }, headers={"Cache-Control": "no-store"})


@router.post("/message")
def send_message(request: Request, slug: str, form: dict = Depends(read_form),
                 provider: NPCProvider = Depends(npc_provider), db: Session = Depends(get_session),
                 user: User = Depends(current_user)):
    try:
        turn = PlayerTurn.model_validate(form)
    except ValidationError as exc:
        raise HTTPException(422, "Введите реплику длиной от 1 до 800 символов.") from exc
    config = request.app.state.settings
    story.speak(db, user.id, slug, turn, provider,
                live_timeout=config.llm_timeout if config.llm_provider == "openai" else None)
    db.commit()
    return back_to_scene(request, slug)


@router.post("/hint")
def reveal_hint(request: Request, slug: str, form: dict = Depends(read_form),
                db: Session = Depends(get_session), user: User = Depends(current_user)):
    db.execute(text("BEGIN IMMEDIATE"))
    state = story.load_case(db, user.id, slug)
    if state.run.outcome or form.get("revision") != str(state.run.revision) or not state.hint:
        raise HTTPException(409, "Этот ход уже завершён.")
    db.execute(insert(HintView).values(conversation_id=state.run.conversation_id,
                                       revision=state.run.revision).on_conflict_do_nothing())
    db.commit()
    return back_to_scene(request, slug)


@router.post("/finish")
def finish_call(request: Request, slug: str, form: dict = Depends(read_form),
                db: Session = Depends(get_session), user: User = Depends(current_user)):
    if set(form) != {"revision"} or not form["revision"].isascii() or not form["revision"].isdecimal():
        raise HTTPException(422, "Неверный номер хода")
    if len(form["revision"]) > 16:
        raise HTTPException(422, "Неверный номер хода")
    story.finish(db, user.id, slug, int(form["revision"]))
    db.commit()
    return back_to_scene(request, slug)

