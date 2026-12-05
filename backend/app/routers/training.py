import gzip
import hashlib
import hmac
import json

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user, member_user
from ..models import ModelVersion, TrainingRun, User, utcnow
from ..quant.data import TF_MS
from ..services import kaggle
from ..services import signals as sigsvc
from ..services.notify import notify

router = APIRouter(tags=["training"])
MAX_UPLOAD = 25 * 1024 * 1024


class StartBody(BaseModel):
    symbols: list[str] = Field(min_length=1, max_length=8)
    timeframe: str = "1h"
    bars: int = Field(20000, ge=5000, le=60000)

    @field_validator("symbols")
    @classmethod
    def _s(cls, v: list[str]) -> list[str]:
        out = [s.strip().upper() for s in v]
        if any(not s.isalnum() or len(s) > 15 for s in out):
            raise ValueError("Invalid symbol")
        return out

    @field_validator("timeframe")
    @classmethod
    def _t(cls, v: str) -> str:
        if v not in TF_MS:
            raise ValueError(f"timeframe must be one of {list(TF_MS)}")
        return v


def run_dict(r: TrainingRun) -> dict:
    return {"id": r.id, "status": r.status, "symbols": r.symbols, "timeframe": r.timeframe, "bars": r.bars,
            "error": r.error, "model_version_id": r.model_version_id,
            "passed": (r.metrics or {}).get("passed"), "created_at": r.created_at.isoformat(),
            "finished_at": r.finished_at.isoformat() if r.finished_at else None}


@router.get("/api/training/config")
def cfg(_: User = Depends(current_user)):
    return {"kaggle_configured": kaggle.configured(), "timeframes": list(TF_MS)}


@router.get("/api/training")
def list_runs(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return [run_dict(r) for r in db.scalars(select(TrainingRun).order_by(TrainingRun.id.desc()).limit(20)).all()]


@router.post("/api/training/start")
def start(body: StartBody, user: User = Depends(member_user), db: Session = Depends(get_db)):
    try:
        run = kaggle.start_training(db, user.id, body.symbols, body.timeframe, body.bars)
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    if run.status == "failed":
        raise HTTPException(502, run.error)
    return run_dict(run)


def _authorize(run_id: int, token: str | None, db: Session) -> TrainingRun:
    run = db.get(TrainingRun, run_id)
    if not run or run.status != "running" or not token or not run.token_hash:
        raise HTTPException(403, "Forbidden")
    if not hmac.compare_digest(hashlib.sha256(token.encode()).hexdigest(), run.token_hash):
        raise HTTPException(403, "Forbidden")
    return run


@router.post("/api/internal/training/{run_id}/complete")
async def complete(run_id: int, metrics: str = Form(...), model: UploadFile = File(...),
                   x_run_token: str | None = Header(None), db: Session = Depends(get_db)):
    run = _authorize(run_id, x_run_token, db)
    raw = await model.read(MAX_UPLOAD + 1)
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, "Model too large")
    try:
        meta = json.loads(gzip.decompress(raw))
        m = json.loads(metrics)
        assert set(meta["sides"]) == {"long", "short"}
    except Exception:
        raise HTTPException(400, "Malformed model upload")
    passed = bool(m.get("passed"))
    mv = ModelVersion(timeframe=meta["timeframe"], symbols=meta["symbols"], metrics=m, artifact=raw,
                      status="ready" if passed else "rejected", training_run_id=run.id)
    db.add(mv)
    db.flush()
    if passed:
        db.execute(update(ModelVersion).values(is_active=False))
        mv.is_active = True
    run.status, run.metrics, run.model_version_id = "completed", m, mv.id
    run.finished_at, run.token_hash = utcnow(), ""  # token is single use
    db.commit()
    kaggle.prune_models(db)
    sigsvc.reset_cache()
    notify(db, "training", "Training finished" + (" - model activated" if passed else " - model rejected"),
           f"Model #{mv.id}: " + ("passed the out-of-sample checks." if passed else
                                   "no side beat the out-of-sample checks, so it was NOT activated."))
    return {"ok": True, "model_id": mv.id}


@router.post("/api/internal/training/{run_id}/fail")
def fail(run_id: int, error: str = Form(""), x_run_token: str | None = Header(None), db: Session = Depends(get_db)):
    run = _authorize(run_id, x_run_token, db)
    run.status, run.error, run.finished_at, run.token_hash = "failed", error[-1000:], utcnow(), ""
    db.commit()
    notify(db, "training", "Training failed", error[-200:])
    return {"ok": True}
