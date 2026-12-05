from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session, defer

from ..db import get_db
from ..deps import current_user, member_user
from ..models import ModelVersion
from ..services import signals as svc
from ..services.notify import notify

router = APIRouter(prefix="/api/models", tags=["models"], dependencies=[Depends(current_user)])


def model_dict(m: ModelVersion) -> dict:
    return {"id": m.id, "timeframe": m.timeframe, "symbols": m.symbols, "metrics": m.metrics, "status": m.status,
            "is_active": m.is_active, "created_at": m.created_at.isoformat(), "training_run_id": m.training_run_id}


@router.get("")
def list_models(db: Session = Depends(get_db)):
    q = select(ModelVersion).options(defer(ModelVersion.artifact)).order_by(ModelVersion.id.desc())
    return [model_dict(m) for m in db.scalars(q).all()]


@router.post("/{mid}/activate", dependencies=[Depends(member_user)])
def activate(mid: int, db: Session = Depends(get_db)):
    m = db.get(ModelVersion, mid)
    if not m:
        raise HTTPException(404, "Model not found")
    db.execute(update(ModelVersion).values(is_active=False))
    m.is_active = True
    db.commit()
    svc.reset_cache()
    notify(db, "system", f"Model #{m.id} activated", f"{m.timeframe} · {', '.join(m.symbols)}", telegram=False)
    return model_dict(m)


@router.post("/deactivate", dependencies=[Depends(member_user)])
def deactivate(db: Session = Depends(get_db)):
    db.execute(update(ModelVersion).values(is_active=False))
    db.commit()
    svc.reset_cache()
    return {"ok": True}
