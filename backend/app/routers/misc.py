import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_config
from ..db import get_db
from ..deps import current_user, member_user
from ..models import AppSettings, Notification, NotificationRead, User
from ..quant.data import asset_class, fetch_klines, has_twelvedata_key, normalize_symbol, valid_symbol

router = APIRouter(prefix="/api", tags=["misc"])


class SettingsBody(BaseModel):
    symbols: list[str] = Field(min_length=1, max_length=12)
    paused: bool = False
    notify_telegram: bool = False
    telegram_chat_id: str = Field("", max_length=64)

    @field_validator("symbols")
    @classmethod
    def _s(cls, v: list[str]) -> list[str]:
        out = list(dict.fromkeys(normalize_symbol(s) for s in v))
        if any(not valid_symbol(s) for s in out):
            raise ValueError("Market names look like BTCUSDT, XAU/USD or EUR/USD")
        return out


def settings_dict(s: AppSettings) -> dict:
    return {"symbols": s.symbols, "paused": s.paused, "notify_telegram": s.notify_telegram,
            "telegram_chat_id": s.telegram_chat_id, "telegram_available": bool(get_config().telegram_bot_token),
            "twelvedata_available": has_twelvedata_key()}


@router.get("/settings")
def get_settings(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return settings_dict(db.get(AppSettings, 1))


@router.put("/settings")
def put_settings(body: SettingsBody, _: User = Depends(member_user), db: Session = Depends(get_db)):
    s = db.get(AppSettings, 1)
    cfg = get_config()
    for sym in [x for x in body.symbols if x not in s.symbols]:  # only check newly added markets
        if asset_class(sym) == "markets" and not has_twelvedata_key():
            raise HTTPException(422, "Gold/forex needs a Twelve Data key. Add TWELVEDATA_API_KEY on the server.")
        try:
            fetch_klines(sym, "1h", 2, bases=cfg.market_bases)
        except Exception:
            raise HTTPException(422, f"Could not find {sym}. Check the spelling, or your data plan may not include it.")
    s.symbols, s.paused = body.symbols, body.paused
    s.notify_telegram, s.telegram_chat_id = body.notify_telegram, body.telegram_chat_id.strip()
    db.commit()
    return settings_dict(s)


_prices: dict[str, tuple[float, float | None]] = {}


def _price(sym: str) -> float | None:
    ttl = 60 if asset_class(sym) == "crypto" else 900   # protect free-plan credits for gold/forex
    hit = _prices.get(sym)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    try:
        p = float(fetch_klines(sym, "1h", 1, bases=get_config().market_bases)["close"].iloc[-1])
        _prices[sym] = (time.time(), p)
        return p
    except Exception:
        _prices[sym] = (time.time() - ttl + 60, hit[1] if hit else None)  # retry in a minute
        return hit[1] if hit else None


@router.get("/market/prices")
def prices(symbols: str, _: User = Depends(current_user)):
    syms = [normalize_symbol(x) for x in symbols.split(",") if x.strip()][:12]
    return {sym: _price(sym) for sym in syms if valid_symbol(sym)}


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
