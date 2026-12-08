from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, defer

from ..db import get_db
from ..deps import current_user, member_user
from ..models import ModelVersion
from ..services import signals as svc
from ..services.models import activate_model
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
    activate_model(db, m)
    notify(db, "system", f"AI model #{m.id} turned on",
           f"Now watching {', '.join(m.symbols)} on the {m.timeframe} chart.", telegram=False)
    return model_dict(m)


@router.post("/{mid}/deactivate", dependencies=[Depends(member_user)])
def deactivate(mid: int, db: Session = Depends(get_db)):
    m = db.get(ModelVersion, mid)
    if not m:
        raise HTTPException(404, "Model not found")
    m.is_active = False
    db.commit()
    svc.reset_cache()
    return model_dict(m)
