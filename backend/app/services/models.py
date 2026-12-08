from sqlalchemy import select
from sqlalchemy.orm import Session, defer

from ..models import ModelVersion
from . import signals


def activate_model(db: Session, mv: ModelVersion) -> None:
    """Turn a model on. Only models that cover the same markets are turned off,
    so a crypto model and a gold/forex model can run side by side."""
    mine = set(mv.symbols)
    others = db.scalars(select(ModelVersion).options(defer(ModelVersion.artifact))
                        .where(ModelVersion.is_active.is_(True), ModelVersion.id != mv.id)).all()
    for o in others:
        if mine & set(o.symbols):
            o.is_active = False
    mv.is_active = True
    db.commit()
    signals.reset_cache()
