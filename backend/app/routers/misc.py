from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_config
from ..db import get_db
from ..deps import current_user, member_user
from ..models import AppSettings, Notification, NotificationRead, User
from ..quant.data import fetch_klines

router = APIRouter(prefix="/api", tags=["misc"])


class SettingsBody(BaseModel):
    symbols: list[str] = Field(min_length=1, max_length=12)
    paused: bool = False
    notify_telegram: bool = False
    telegram_chat_id: str = Field("", max_length=64)

    @field_validator("symbols")
    @classmethod
    def _s(cls, v: list[str]) -> list[str]:
        out = list(dict.fromkeys(s.strip().upper() for s in v))
        if any(not s.isalnum() or len(s) > 15 for s in out):
            raise ValueError("Symbols must look like BTCUSDT")
        return out


def settings_dict(s: AppSettings) -> dict:
    return {"symbols": s.symbols, "paused": s.paused, "notify_telegram": s.notify_telegram,
            "telegram_chat_id": s.telegram_chat_id, "telegram_available": bool(get_config().telegram_bot_token)}


@router.get("/settings")
def get_settings(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return settings_dict(db.get(AppSettings, 1))


@router.put("/settings")
def put_settings(body: SettingsBody, _: User = Depends(member_user), db: Session = Depends(get_db)):
    s = db.get(AppSettings, 1)
    cfg = get_config()
    for sym in body.symbols:  # reject typos early
        try:
            fetch_klines(sym, "1h", 2, bases=cfg.market_bases)
        except Exception:
            raise HTTPException(422, f"{sym} was not found on the exchange")
    s.symbols, s.paused = body.symbols, body.paused
    s.notify_telegram, s.telegram_chat_id = body.notify_telegram, body.telegram_chat_id.strip()
    db.commit()
    return settings_dict(s)


@router.get("/market/prices")
def prices(symbols: str, _: User = Depends(current_user)):
    cfg = get_config()
    out = {}
    for sym in [x.strip().upper() for x in symbols.split(",") if x.strip()][:12]:
        try:
            out[sym] = float(fetch_klines(sym, "1h", 1, bases=cfg.market_bases)["close"].iloc[-1])
        except Exception:
            out[sym] = None
    return out


@router.get("/notifications")
def notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rd = db.get(NotificationRead, user.id)
    last = rd.last_read_id if rd else 0
    rows = db.scalars(select(Notification).order_by(Notification.id.desc()).limit(30)).all()
    unread = db.scalar(select(func.count(Notification.id)).where(Notification.id > last)) or 0
    return {"unread": unread, "items": [{"id": n.id, "kind": n.kind, "title": n.title, "body": n.body,
                                          "data": n.data, "created_at": n.created_at.isoformat(),
                                          "unread": n.id > last} for n in rows]}


@router.post("/notifications/read-all")
def read_all(user: User = Depends(current_user), db: Session = Depends(get_db)):
    top = db.scalar(select(func.max(Notification.id))) or 0
    rd = db.get(NotificationRead, user.id)
    if rd:
        rd.last_read_id = top
    else:
        db.add(NotificationRead(user_id=user.id, last_read_id=top))
    db.commit()
    return {"ok": True}


@router.get("/health", include_in_schema=False)
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {"ok": True}
