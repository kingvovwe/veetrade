import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import scheduler
from .config import get_config
from .db import Base, SessionLocal, engine
from .models import AppSettings
from .quant import data as market_data
from .routers import analytics, auth, misc, models, signals, training

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
cfg = get_config()
market_data.set_twelvedata_key(cfg.twelvedata_api_key)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        auth.ensure_guest(db)
        if not db.get(AppSettings, 1):
            db.add(AppSettings(id=1, symbols=["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]))
            db.commit()
    sched = scheduler.start() if cfg.enable_scheduler else None
    yield
    if sched:
        sched.shutdown(wait=False)


dev = cfg.environment == "development"
app = FastAPI(title="Signal Platform", lifespan=lifespan,
              docs_url="/docs" if dev else None, redoc_url=None, openapi_url="/openapi.json" if dev else None)
app.add_middleware(CORSMiddleware, allow_origins=cfg.cors_list, allow_credentials=False,
                   allow_methods=["GET", "POST", "PUT"], allow_headers=["Authorization", "Content-Type", "X-Run-Token"])
for r in (auth.router, signals.router, analytics.router, models.router, training.router, misc.router):
    app.include_router(r)
