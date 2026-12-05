from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import Signal

router = APIRouter(prefix="/api/analytics", tags=["analytics"], dependencies=[Depends(current_user)])
EDGES = [0.0, 0.5, 0.55, 0.6, 0.65, 0.7, 0.8, 1.01]


def _agg(rows: list[Signal]) -> dict:
    n = len(rows)
    wins = sum(1 for r in rows if r.status == "tp_hit")
    tot = sum(r.realized_r or 0 for r in rows)
    return {"n": n, "win_rate": wins / n if n else None, "avg_r": tot / n if n else None, "total_r": tot}


@router.get("/summary")
def summary(db: Session = Depends(get_db)):
    all_ = db.scalars(select(Signal)).all()
    closed = sorted([s for s in all_ if s.status != "open"], key=lambda s: s.closed_at)
    cum, curve = 0.0, []
    for s in closed:
        cum += s.realized_r or 0
        curve.append({"t": s.closed_at.isoformat(), "r": round(cum, 3)})
    by = lambda f: {k: _agg([s for s in closed if f(s) == k]) for k in sorted({f(s) for s in closed})}  # noqa: E731
    bins = []
    for lo, hi in zip(EDGES[:-1], EDGES[1:]):
        grp = [s for s in closed if lo <= s.probability < hi]
        if grp:
            bins.append({"lo": lo, "hi": min(hi, 1.0), "predicted": sum(s.probability for s in grp) / len(grp),
                         "actual": sum(1 for s in grp if s.status == "tp_hit") / len(grp), "n": len(grp)})
    return {"open": sum(1 for s in all_ if s.status == "open"), "total": len(all_), "closed": _agg(closed),
            "equity": curve, "calibration": bins, "by_symbol": by(lambda s: s.symbol),
            "by_side": by(lambda s: s.side), "by_regime": by(lambda s: s.regime)}
