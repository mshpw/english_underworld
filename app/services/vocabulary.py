from datetime import datetime
from hashlib import sha256
import re

from fastapi import HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import selectinload

from app.data.academy import MODULES
from app.data.vocabulary import EXAMPLES, normalize_term
from app.database.models import Conversation, LearningReport, Lesson, Message, VocabularyItem, VocabularyOrigin

STATUSES = {"NEW": "Новое", "LEARNING": "В процессе", "LEARNED": "Изучено"}
SOURCES = {"academy": "Academy", "story": "Story Mode", "report": "Language Report", "legacy": "Ранее сохранено"}
RATINGS = {"forgot": "LEARNING", "repeat": "LEARNING", "know": "LEARNED"}


def clean(value, limit):
    value = " ".join(value.split())
    if not value or len(value) > limit or any(ord(char) < 32 for char in value):
        raise HTTPException(422, "Проверьте содержимое и длину поля.")
    return value


def store(db, uid, term, translation, *, source, reference, context, example=None, **links):
    term = clean(term, 160)
    normalized = normalize_term(term)
    context = clean(context, 1600)
    example = clean(example, 1000) if example else None
    translation = clean(translation, 240) if translation else None
    if translation:
        meaning = normalize_term(translation)
    else:
        # Keep a later manual translation attached to the original selection.
        known_id = db.scalar(select(VocabularyItem.id).join(VocabularyOrigin)
                             .where(VocabularyItem.user_id == uid, VocabularyItem.normalized_form == normalized,
                                    VocabularyOrigin.reference == reference))
        if known_id is not None:
            return known_id
        meaning = "context:" + sha256(normalize_term(context).encode()).hexdigest()
    keys = dict(user_id=uid, normalized_form=normalized, meaning_key=meaning)
    db.execute(insert(VocabularyItem).values(**keys, term=term, translation=translation).on_conflict_do_nothing())
    item_id = db.scalar(select(VocabularyItem.id).filter_by(**keys))
    db.execute(insert(VocabularyOrigin).values(item_id=item_id, source=source, reference=reference, context=context,
               example=example, **links).on_conflict_do_nothing())
    return item_id


def from_lesson(db, uid, skill, index):
    module = MODULES.get(skill)
    if not module or not 0 <= index < len(module.vocabulary):
        raise HTTPException(404, "Слово урока не найдено.")
    term, meaning = module.vocabulary[index]
    lesson_id = db.scalar(select(Lesson.id).where(Lesson.slug == skill))
    return store(db, uid, term, meaning, source="academy", reference=f"lesson/{skill}/{index}",
                 context=module.title, example=EXAMPLES[skill][term], lesson_id=lesson_id)


def glossary_match(term, context):
    candidates = {(meaning, EXAMPLES[module.skill][word])
                  for module in MODULES.values() for word, meaning in module.vocabulary
                  if normalize_term(word) == term}
    for meaning, example in candidates:
        if normalize_term(example) == normalize_term(context):
            return meaning, example
    # Several classroom words have common other senses (a watch, to suspect, safe).
    ambiguous = {"watch", "guard", "work", "live", "key", "carry", "call", "leave", "first",
                 "suspect", "open", "safe", "meet", "see", "find"}
    if len(candidates) == 1 and term not in ambiguous:
        return next(iter(candidates))
    return None, None


def from_dialogue(db, uid, mid, fields):
    if set(fields) - {"term", "translation"}:
        raise HTTPException(422, "Неизвестное поле.")
    msg = db.scalar(select(Message).join(Conversation).where(Message.id == mid, Message.role == "npc",
                                                            Conversation.user_id == uid))
    if not msg:
        raise HTTPException(404, "Реплика свидетеля не найдена.")
    term = clean(fields.get("term", ""), 160)
    normalized = normalize_term(term)
    if not re.search("[a-z]", normalized) or not re.search(
            r"(?<![\w'])" + re.escape(normalized) + r"(?![\w'])", normalize_term(msg.body)):
        raise HTTPException(422, "Введите целое слово или выражение из этой реплики.")
    meaning, example = glossary_match(normalized, msg.body)
    supplied = fields.get("translation", "").strip()
    if supplied and normalize_term(supplied) != normalize_term(meaning or ""):
        meaning, example = supplied, None
    return store(db, uid, term, meaning, source="story", reference=f"line/{mid}", context=msg.body,
                 example=example or msg.body, message_id=mid, mission_id=msg.conversation.mission_id)


def from_report(db, uid, rid, index=None):
    report = db.get(LearningReport, rid)
    if not report or report.user_id != uid or not report.details or not report.conversation:
        raise HTTPException(404, "Отчёт не найден.")
    suggestions = report.details["analysis"]["suggested_vocabulary"]
    if index is not None and not 0 <= index < len(suggestions):
        raise HTTPException(404, "Слово не найдено.")
    indices = range(len(suggestions)) if index is None else (index,)
    for i in indices:
        word = suggestions[i]
        store(db, uid, word["term"], word["translation_ru"], source="report", reference=f"report/{rid}/{i}",
              context=word["context"], example=word["example"], report_id=rid, mission_id=report.conversation.mission_id)


def totals(db, uid):
    counts = dict.fromkeys(STATUSES, 0)
    counts.update(db.execute(select(VocabularyItem.status, func.count()).where(VocabularyItem.user_id == uid)
                             .group_by(VocabularyItem.status)).all())
    return dict(**counts, total=sum(counts.values()), pending=counts["NEW"] + counts["LEARNING"])


def entries(db, uid, q, status, source):
    if (status and status not in STATUSES) or (source and source not in SOURCES):
        raise HTTPException(422, "Неизвестный фильтр.")
    query = select(VocabularyItem).where(VocabularyItem.user_id == uid)
    if q.strip():
        needle = normalize_term(q)
        query = query.where(VocabularyItem.normalized_form.contains(needle, autoescape=True) |
                            VocabularyItem.meaning_key.contains(needle, autoescape=True) &
                            VocabularyItem.translation.is_not(None))
    if status:
        query = query.where(VocabularyItem.status == status)
    if source:
        origin = VocabularyItem.origins
        query = query.where(~origin.any() if source == "legacy" else origin.any(VocabularyOrigin.source == source))
    return db.scalars(query.options(selectinload(VocabularyItem.origins))
                      .order_by(VocabularyItem.normalized_form, VocabularyItem.id)).all()


def owned(db, uid, item_id):
    item = db.scalar(select(VocabularyItem).where(VocabularyItem.user_id == uid, VocabularyItem.id == item_id))
    if item is None:
        raise HTTPException(404, "Словарная запись не найдена.")
    return item


def next_card(db, uid):
    return db.scalar(select(VocabularyItem).where(VocabularyItem.user_id == uid,
                     VocabularyItem.status.in_(("NEW", "LEARNING")))
                     .order_by(VocabularyItem.last_reviewed_at, VocabularyItem.id).limit(1))


def change(db, uid, item_id, action, fields):
    item = owned(db, uid, item_id)
    if fields.get("revision") != str(item.revision):
        raise HTTPException(409, "Запись изменилась. Откройте актуальную карточку.")
    if action == "delete" and set(fields) == {"revision"}:
        db.execute(delete(VocabularyItem).where(VocabularyItem.id == item.id, VocabularyItem.user_id == uid))
        return
    if action == "status" and set(fields) == {"revision", "status"} and fields["status"] in STATUSES:
        item.status = fields["status"]
    elif action == "review" and set(fields) == {"revision", "rating"} and fields["rating"] in RATINGS:
        if item.status == "LEARNED":
            raise HTTPException(409, "Сначала верните карточку в повторение.")
        item.status = RATINGS[fields["rating"]]
        item.last_reviewed_at = datetime.utcnow()
    elif action == "translate" and set(fields) == {"revision", "translation"} and not item.translation:
        meaning = clean(fields["translation"], 240)
        key = normalize_term(meaning)
        if db.scalar(select(VocabularyItem.id).where(VocabularyItem.user_id == uid,
                     VocabularyItem.normalized_form == item.normalized_form, VocabularyItem.meaning_key == key)):
            raise HTTPException(409, "Карточка с этим значением уже есть в словаре.")
        item.translation, item.meaning_key = meaning, key
    else:
        raise HTTPException(422, "Недопустимое изменение карточки.")
    item.revision += 1
