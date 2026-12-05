import logging

import requests
from sqlalchemy.orm import Session

from ..config import get_config
from ..models import AppSettings, Notification

log = logging.getLogger("notify")


def notify(db: Session, kind: str, title: str, body: str, data: dict | None = None, telegram: bool = True) -> None:
    db.add(Notification(kind=kind, title=title[:120], body=body[:400], data=data or {}))
    db.commit()
    cfg = get_config()
    s = db.get(AppSettings, 1)
    if telegram and s and s.notify_telegram and s.telegram_chat_id and cfg.telegram_bot_token:
        try:
            requests.post(
                f"https://api.telegram.org/bot{cfg.telegram_bot_token}/sendMessage",
                json={"chat_id": s.telegram_chat_id, "text": f"{title}\n{body}"}, timeout=10,
            )
        except requests.RequestException as e:
            log.warning("telegram failed: %s", e)
