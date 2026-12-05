import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.background import BackgroundScheduler

from .config import get_config
from .db import SessionLocal
from .services import kaggle, signals

log = logging.getLogger("scheduler")


def _scan_job():
    with SessionLocal() as db:
        try:
            signals.scan(db)
            signals.evaluate_open(db)
        except Exception:
            log.exception("scan job failed")
            db.rollback()


def _training_job():
    with SessionLocal() as db:
        try:
            if kaggle.configured():
                kaggle.poll_runs(db)
        except Exception:
            log.exception("training poll failed")
            db.rollback()


def start() -> BackgroundScheduler:
    cfg = get_config()
    s = BackgroundScheduler(timezone="UTC")
    s.add_job(_scan_job, "interval", seconds=cfg.scan_interval_seconds, max_instances=1, coalesce=True,
              next_run_time=datetime.now(timezone.utc) + timedelta(seconds=15))
    s.add_job(_training_job, "interval", seconds=60, max_instances=1, coalesce=True)
    s.start()
    return s
