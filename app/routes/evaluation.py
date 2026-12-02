from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select, text
from app.services.vocabulary import from_report
from sqlalchemy.orm import Session

from app.data.academy import MODULES
from app.data.progression import REWARDS
from app.database.models import LearningReport, User
from app.database.session import get_session
from app.routes.pages import templates
from app.services.evaluation import evaluate_case, finished_case, report_for
from app.services.evaluation_rules import ERROR_LABELS, LABELS, MIN_SAMPLES, OBJECTIVE_ERRORS, WEIGHTS
from app.services.profile import current_user
from app.services.story import load_case, mission_xp

router = APIRouter(prefix="/learning-report")


def dossier_page(request, db, user_id, cid, report_id=None, error=None, status=200):
    run = finished_case(db, user_id, cid)
    slug = run.conversation.mission.slug
    mode = request.app.state.settings.evaluator_provider
    saved = report_for(db, cid, mode)
    if report_id is not None:
        entry = db.get(LearningReport, report_id)
        if not entry or entry.user_id != user_id or entry.conversation_id != cid:
            raise HTTPException(404, "Отчёт не найден.")
    else:
        entry = saved or db.scalar(select(LearningReport).where(LearningReport.conversation_id == cid)
                                   .order_by(LearningReport.id.desc()).limit(1))
    return templates.TemplateResponse(request, "case_report.html", {
        "state": load_case(db, user_id, slug), "cid": cid, "slug": slug, "xp": mission_xp(db, user_id, slug),
        "entry": entry, "mode": mode, "can_evaluate": saved is None, "error": error, "labels": LABELS,
        "modules": MODULES, "mastery_xp": REWARDS["skill_mastered"], "weights": WEIGHTS, "min_samples": MIN_SAMPLES,
        "objective_types": OBJECTIVE_ERRORS, "error_labels": ERROR_LABELS}, status_code=status)


@router.get("/case/{cid}")
def case_report(request: Request, cid: int, report_id: int | None = None,
                db: Session = Depends(get_session), user: User = Depends(current_user)):
    return dossier_page(request, db, user.id, cid, report_id)


@router.post("/case/{cid}/evaluate")
def analyze(request: Request, cid: int, db: Session = Depends(get_session), user: User = Depends(current_user)):
    uid = user.id
    try:
        rid = evaluate_case(db, uid, cid, request.app.state.settings, request.app.state.evaluator)
    except HTTPException as exc:
        db.rollback()
        if exc.status_code == 404:
            raise
        return dossier_page(request, db, uid, cid, error=exc.detail, status=exc.status_code)
    return RedirectResponse(request.url_for("case_report", cid=cid).include_query_params(report_id=rid), 303)


@router.post("/{rid}/word/{index}")
def save_word(request: Request, rid: int, index: int, db: Session = Depends(get_session), user: User = Depends(current_user)):
    db.execute(text("BEGIN IMMEDIATE"))
    from_report(db, user.id, rid, index)
    db.commit()
    return RedirectResponse(request.url_for("vocabulary"), 303)


@router.post("/{rid}/words")
def save_all_words(request: Request, rid: int, db: Session = Depends(get_session), user: User = Depends(current_user)):
    db.execute(text("BEGIN IMMEDIATE"))
    from_report(db, user.id, rid)
    db.commit()
    return RedirectResponse(request.url_for("vocabulary"), 303)
