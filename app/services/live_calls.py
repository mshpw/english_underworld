from contextlib import contextmanager
import time
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.database.models import LiveCallSlot

MIN_INTERVAL = 2.0


@contextmanager
def live_call(db: Session, conversation_id: int, timeout: float):
    """Caller holds BEGIN IMMEDIATE. Commit only the reservation before network I/O."""
    now = time.time()
    slot = db.get(LiveCallSlot, conversation_id)
    if slot is None:
        slot = LiveCallSlot(conversation_id=conversation_id)
        db.add(slot)
    elif slot.owner and slot.expires > now:
        raise HTTPException(409, "Live AI уже обрабатывает ход. Дождитесь ответа.")
    elif slot.next_allowed > now:
        raise HTTPException(429, "Подождите две секунды перед следующей отправкой.")
    owner = uuid4().hex
    slot.owner = owner
    slot.expires = now + timeout * 4 + 10
    slot.next_allowed = now + MIN_INTERVAL
    db.commit()

    release = update(LiveCallSlot).where(LiveCallSlot.conversation_id == conversation_id,
                                         LiveCallSlot.owner == owner).values(owner=None)
    try:
        yield
        # The turn and the release are committed together by the route.
        if db.execute(release).rowcount != 1:
            raise HTTPException(409, "Срок ожидания истёк. Обновите разговор.")
    except Exception:
        db.rollback()
        db.execute(release)
        db.commit()
        raise

