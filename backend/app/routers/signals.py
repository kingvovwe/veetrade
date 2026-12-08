from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user, member_user
from ..models import Signal
from ..services import signals as svc

router = APIRouter(prefix="/api/signals", tags=["signals"], dependencies=[Depends(current_user)])


@router.get("")
def list_signals(status: str | None = None, symbol: str | None = None, limit: int = Query(50, le=200),
                 offset: int = 0, db: Session = Depends(get_db)):
    q = select(Signal).order_by(Signal.generated_at.desc())
    if status == "closed":
        q = q.where(Signal.status != "open")
    elif status:
        q = q.where(Signal.status == status)
    if symbol:
        q = q.where(Signal.symbol == symbol.upper())
    return [svc.signal_dict(s) for s in db.scalars(q.limit(limit).offset(offset)).all()]


@router.get("/{sid}")
def get_signal(sid: int, db: Session = Depends(get_db)):
    s = db.get(Signal, sid)
    if not s:
        raise HTTPException(404, "Signal not found")
    return svc.signal_dict(s)


@router.post("/scan", dependencies=[Depends(member_user)])
def scan_now(db: Session = Depends(get_db)):
    r = svc.scan(db, force=True)
    r["closed"] = svc.evaluate_open(db, force=True)
    return r
