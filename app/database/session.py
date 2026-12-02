from pathlib import Path

from fastapi import Request
from sqlalchemy import URL, create_engine, event, inspect, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.data.academy import MODULES
from app.data.catalog import DEMO_HANDLE, DEMO_NAME
from app.data.progression import MISSIONS
from app.database.models import Base, Lesson, Mission, User
from app.database.upgrade import allow_optional_lesson, upgrade_reports, upgrade_vocabulary
from app.services.rewards import credit_existing_achievements


def open_engine(path: Path) -> Engine:
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(URL.create("sqlite", database=str(path)),
                           connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    return engine


def initialize(engine: Engine) -> None:
    allow_optional_lesson(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        upgrade_reports(conn)
        upgrade_vocabulary(conn)
        Base.metadata.create_all(conn)
        if "task_key" not in {col["name"] for col in inspect(conn).get_columns("skill_evidence")}:
            conn.exec_driver_sql("ALTER TABLE skill_evidence ADD COLUMN task_key VARCHAR")
        if "hint_used" not in {col["name"] for col in inspect(conn).get_columns("story_turns")}:
            conn.exec_driver_sql("ALTER TABLE story_turns ADD COLUMN hint_used BOOLEAN")
        if "disclosed_fact" not in {col["name"] for col in inspect(conn).get_columns("story_turns")}:
            conn.exec_driver_sql("ALTER TABLE story_turns ADD COLUMN disclosed_fact VARCHAR")
        # Foundation databases already have this table. Keep their rows and foreign keys.
        columns = {col["name"] for col in inspect(conn).get_columns("user_lesson_progress")}
        for name, definition in (
            ("status", "TEXT NOT NULL DEFAULT 'IN_PROGRESS'"),
            ("material_read", "BOOLEAN NOT NULL DEFAULT 0"),
            ("best_score", "INTEGER"), ("completed_at", "DATETIME"),
        ):
            if name not in columns:
                conn.exec_driver_sql(f"ALTER TABLE user_lesson_progress ADD COLUMN {name} {definition}")
        conn.execute(insert(User).values(handle=DEMO_HANDLE, display_name=DEMO_NAME)
                     .on_conflict_do_nothing(index_elements=["handle"]))
        for module in MODULES.values():
            fields = {"title": module.title, "summary": module.summary}
            conn.execute(insert(Lesson).values(slug=module.skill, **fields)
                         .on_conflict_do_update(index_elements=["slug"], set_=fields))
        lesson_id = conn.scalar(select(Lesson.id).where(Lesson.slug == "question_formation"))
        conn.execute(update(Mission).where(Mission.slug == "the-night-call")
                     .values(slug="the_night_call", required_lesson_id=lesson_id))
        for slug, definition in MISSIONS.items():
            fields = {"title": definition.title, "summary": definition.summary}
            conn.execute(insert(Mission).values(slug=slug, **fields,
                         required_lesson_id=lesson_id if slug == "the_night_call" else None)
                         .on_conflict_do_update(index_elements=["slug"], set_=fields))
        credit_existing_achievements(conn)


def get_session(request: Request):
    with Session(request.app.state.engine) as session:
        yield session

