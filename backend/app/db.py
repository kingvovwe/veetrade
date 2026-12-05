from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import get_config

_cfg = get_config()
_url = _cfg.sqlalchemy_url
_kwargs: dict = {"pool_pre_ping": True}
if not _url.startswith("sqlite"):
    # Supabase free tier has a small connection limit: keep the pool tiny.
    _kwargs.update(pool_size=3, max_overflow=2, pool_recycle=300)

engine = create_engine(_url, **_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
