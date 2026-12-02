from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import APP_DIR
from app.database.models import Investigation, LearningReport, User
from app.data.story.night_call import CASES
from app.database.session import get_session
from app.services.profile import current_user
from app.services.academy import STATUS_LABELS
from app.services.progression import MISSION_LABELS, MissionLocked, Progression
from app.services.analytics import learning_overview
from app.services.recommendations import next_action
from app.data.academy import MODULES

router = APIRouter(default_response_class=HTMLResponse)
templates = Jinja2Templates(directory=APP_DIR / "templates")


@router.get("/")
def dashboard(request: Request, session: Session = Depends(get_session), user: User = Depends(current_user)):
    data = learning_overview(session, user.id)
    #data.update(action=next_action(data, request.app.state.settings.evaluator_provider), user=user,
                #modules=MODULES, mission_labels=MISSION_LABELS)
    data.update(action=next_action(data, request.app.state.settings.evaluator_provider), user=user,
            profile=user, modules=MODULES, mission_labels=MISSION_LABELS)
    return templates.TemplateResponse(request, "dashboard.html", data)


@router.get("/story")
def story(request: Request, session: Session = Depends(get_session), user: User = Depends(current_user)):
    return templates.TemplateResponse(request, "story.html", {
        "missions": Progression(session, user.id).missions(),
        "mission_labels": MISSION_LABELS, "levels": STATUS_LABELS})


@router.get("/story/{slug}")
def dossier(request: Request, slug: str, session: Session = Depends(get_session), user: User = Depends(current_user)):
    try:
        access = Progression(session, user.id).require_access(slug)
    except MissionLocked as locked:
        return templates.TemplateResponse(request, "story.html", {
            "missions": [locked.access], "mission_labels": MISSION_LABELS, "levels": STATUS_LABELS,
        }, status_code=403)
    return templates.TemplateResponse(request, "dossier.html", {
        "access": access, "mission_labels": MISSION_LABELS, "playable": slug in CASES,
        "run": session.get(Investigation, (user.id, access.mission.id)),
    })


@router.get("/learning-report")
def report(request: Request, session: Session = Depends(get_session), user: User = Depends(current_user)):
    query = select(LearningReport).where(LearningReport.user_id == user.id).order_by(LearningReport.id.desc())
    cases = session.scalars(select(Investigation).where(Investigation.user_id == user.id, Investigation.outcome.is_not(None)))
    return templates.TemplateResponse(request, "report.html", {"reports": session.scalars(query).all(), "cases": cases.all()})

