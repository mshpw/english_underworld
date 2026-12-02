from sqlalchemy import inspect
from sqlalchemy.engine import Engine
from app.database.models import LearningReport, VocabularyItem
from app.data.vocabulary import normalize_term


def upgrade_vocabulary(conn):
    inspector = inspect(conn)
    if not inspector.has_table("vocabulary_items"):
        return
    columns = {c["name"] for c in inspector.get_columns("vocabulary_items")}
    if "normalized_form" in columns:
        return
    if columns != {"id", "user_id", "term", "translation"}:
        raise RuntimeError("Unknown vocabulary schema")
    conn.exec_driver_sql("ALTER TABLE vocabulary_items RENAME TO vocabulary_items_legacy")
    conn.exec_driver_sql("DROP INDEX IF EXISTS ix_vocabulary_items_user_id")
    table = VocabularyItem.__table__
    table.create(conn)
    seen = set()
    for row in conn.exec_driver_sql("SELECT * FROM vocabulary_items_legacy ORDER BY id").mappings():
        term, meaning = normalize_term(row["term"]), normalize_term(row["translation"])
        key = (row["user_id"], term, meaning)
        if key in seen:
            meaning = f"legacy:{row['id']}:{meaning}"
        seen.add(key)
        conn.execute(table.insert().values(**row, normalized_form=term, meaning_key=meaning, added_at=None))
    conn.exec_driver_sql("DROP TABLE vocabulary_items_legacy")


def upgrade_reports(conn):
    inspector = inspect(conn)
    if not inspector.has_table("learning_reports"):
        return
    columns = {col["name"] for col in inspector.get_columns("learning_reports")}
    if "conversation_id" in columns:
        return
    if columns != {"id", "user_id", "created_at", "language_score", "communication_score", "feedback"}:
        raise RuntimeError("Unknown learning report schema")
    # Keep historical scores and IDs while allowing missing scores for new reports.
    conn.exec_driver_sql("ALTER TABLE learning_reports RENAME TO learning_reports_legacy")
    conn.exec_driver_sql("DROP INDEX IF EXISTS ix_learning_reports_user_id")
    LearningReport.__table__.create(conn)
    fields = "id, user_id, created_at, language_score, communication_score, feedback"
    conn.exec_driver_sql(f"INSERT INTO learning_reports ({fields}) SELECT {fields} FROM learning_reports_legacy")
    conn.exec_driver_sql("DROP TABLE learning_reports_legacy")


def allow_optional_lesson(engine: Engine):
    """SQLite needs a table copy to relax the Foundation NOT NULL constraint."""
    with engine.connect() as conn:
        inspector = inspect(conn)
        if not inspector.has_table("missions"):
            return
        columns = inspector.get_columns("missions")
        if next(col for col in columns if col["name"] == "required_lesson_id")["nullable"]:
            return
        if {col["name"] for col in columns} != {"id", "slug", "title", "summary", "required_lesson_id"}:
            raise RuntimeError("Unrecognized missions schema; original database left intact")
        # Keep child references pointing at missions, and keep the original primary keys.
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        try:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            schema_objects = conn.exec_driver_sql("""SELECT sql FROM sqlite_master
                WHERE tbl_name='missions' AND type IN ('index','trigger') AND sql IS NOT NULL""").scalars().all()
            conn.exec_driver_sql("""CREATE TABLE missions_upgrade (
                id INTEGER PRIMARY KEY, slug VARCHAR NOT NULL UNIQUE,
                title VARCHAR NOT NULL, summary VARCHAR NOT NULL,
                required_lesson_id INTEGER REFERENCES lessons(id))""")
            conn.exec_driver_sql("""INSERT INTO missions_upgrade
                SELECT id, slug, title, summary, required_lesson_id FROM missions""")
            conn.exec_driver_sql("DROP TABLE missions")
            conn.exec_driver_sql("ALTER TABLE missions_upgrade RENAME TO missions")
            for statement in schema_objects:
                conn.exec_driver_sql(statement)
            if conn.exec_driver_sql("PRAGMA foreign_key_check").first():
                raise RuntimeError("Mission migration would break foreign keys")
            conn.commit()
        finally:
            conn.rollback()
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")

