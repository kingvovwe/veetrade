import gzip
import hashlib
import hmac
import json

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user, member_user
from ..models import ModelVersion, TrainingRun, User, utcnow
from ..quant.data import TF_MS, asset_class, has_twelvedata_key, normalize_symbol, valid_symbol
from ..services import kaggle
from ..services.models import activate_model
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
        out = list(dict.fromkeys(normalize_symbol(s) for s in v))
        if any(not valid_symbol(s) for s in out):
            raise ValueError("Invalid market name")
        if len({asset_class(s) for s in out}) > 1:
            raise ValueError("Train crypto and gold/forex separately: pick one group at a time.")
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
    return {"kaggle_configured": kaggle.configured(), "timeframes": list(TF_MS),
            "twelvedata_configured": has_twelvedata_key()}


@router.get("/api/training")
def list_runs(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return [run_dict(r) for r in db.scalars(select(TrainingRun).order_by(TrainingRun.id.desc()).limit(20)).all()]


@router.post("/api/training/start")
def start(body: StartBody, user: User = Depends(member_user), db: Session = Depends(get_db)):
    if any(asset_class(x) == "markets" for x in body.symbols) and not has_twelvedata_key():
        raise HTTPException(409, "Gold/forex data needs a Twelve Data key. Add TWELVEDATA_API_KEY on the server.")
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
    run.status, run.metrics, run.model_version_id = "completed", m, mv.id
    run.finished_at, run.token_hash = utcnow(), ""  # token is single use
    db.commit()
    if passed:
        activate_model(db, mv)
    kaggle.prune_models(db)
    sigsvc.reset_cache()
    notify(db, "training", "AI training finished" + (": passed and turned on" if passed else ": not good enough"),
           f"Model #{mv.id}: " + ("it found a pattern that held up on unseen history, so it was turned on." if passed else
                                   "it did not beat guessing on unseen history, so it was NOT turned on."))
    return {"ok": True, "model_id": mv.id}


@router.post("/api/internal/training/{run_id}/fail")
def fail(run_id: int, error: str = Form(""), x_run_token: str | None = Header(None), db: Session = Depends(get_db)):
    run = _authorize(run_id, x_run_token, db)
    run.status, run.error, run.finished_at, run.token_hash = "failed", error[-1000:], utcnow(), ""
    db.commit()
    notify(db, "training", "AI training failed", error[-200:])
    return {"ok": True}
