from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.data.academy import MODULES
from app.database.models import Investigation, Message, User
from app.database.session import get_session
from app.routes.forms import read_form
from app.routes.pages import templates
from app.services import vocabulary as words
from app.services.profile import current_user
from app.services.progression import Progression

router = APIRouter(prefix="/vocabulary")


def source_links(db, uid):
    available = {m.mission.id for m in Progression(db, uid).missions() if m.status in ("IN_PROGRESS", "COMPLETED")}
    return {r.mission_id: r.conversation_id for r in db.scalars(select(Investigation)
            .where(Investigation.user_id == uid, Investigation.mission_id.in_(available)))}


@router.get("")
def vocabulary(request: Request, q: str = Query("", max_length=160), status: str = "", source: str = "",
               db: Session = Depends(get_session), user: User = Depends(current_user)):
    return templates.TemplateResponse(request, "vocabulary.html", {
        "words": words.entries(db, user.id, q, status, source), "counts": words.totals(db, user.id),
        "sources": words.SOURCES, "statuses": words.STATUSES, "q": q, "status": status, "source": source,
        "cases": source_links(db, user.id), "modules": MODULES})


@router.get("/practice")
def practice_words(request: Request, card: int | None = None, answer: bool = False,
                   db: Session = Depends(get_session), user: User = Depends(current_user)):
    item = words.owned(db, user.id, card) if card is not None else words.next_card(db, user.id)
    if item and item.status == "LEARNED":
        return RedirectResponse(request.url_for("practice_words"), 303)
    return templates.TemplateResponse(request, "practice_words.html", {
        "word": item, "answer": answer and card is not None, "sources": words.SOURCES,
        "cases": source_links(db, user.id), "modules": MODULES})


@router.post("/academy/{skill}/{index}")
def add_lesson_word(request: Request, skill: str, index: int, db: Session = Depends(get_session),
                    user: User = Depends(current_user)):
    db.execute(text("BEGIN IMMEDIATE"))
    words.from_lesson(db, user.id, skill, index)
    db.commit()
    target = request.url_for("study", skill=skill).include_query_params(section="theory", saved=index)
    return RedirectResponse(str(target) + "#lexicon", 303)


@router.post("/dialogue/{mid}")
def add_dialogue_word(request: Request, mid: int, form: dict = Depends(read_form),
                      db: Session = Depends(get_session), user: User = Depends(current_user)):
    db.execute(text("BEGIN IMMEDIATE"))
    words.from_dialogue(db, user.id, mid, form)
    msg = db.get(Message, mid)
    if source_links(db, user.id).get(msg.conversation.mission_id) != msg.conversation_id:
        raise HTTPException(403, "У этой беседы нет доступной игровой сцены.")
    slug = msg.conversation.mission.slug
    db.commit()
    target = request.url_for("investigation", slug=slug).include_query_params(saved=mid)
    return RedirectResponse(str(target) + f"#line-{mid}", 303)


@router.post("/items/{item_id}/{action}")
def change_word(request: Request, item_id: int, action: str, form: dict = Depends(read_form),
                db: Session = Depends(get_session), user: User = Depends(current_user)):
    db.execute(text("BEGIN IMMEDIATE"))
    words.change(db, user.id, item_id, action, form)
    db.commit()
    return RedirectResponse(request.url_for("practice_words" if action == "review" else "vocabulary"), 303)
