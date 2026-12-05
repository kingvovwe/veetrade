import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_config
from ..db import get_db
from ..deps import current_user
from ..models import User, utcnow
from ..security import hash_password, make_token, rate_limit, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])
GUEST = "guest"


class Creds(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("username")
    @classmethod
    def _u(cls, v: str) -> str:
        v = v.strip().lower()
        if not re.fullmatch(r"[a-z0-9_.-]{3,32}", v):
            raise ValueError("Use 3-32 letters, numbers, dots, dashes or underscores")
        return v


class Register(Creds):
    password: str = Field(min_length=10, max_length=128)
    code: str = ""


def ensure_guest(db: Session) -> None:
    if not db.scalar(select(User.id).where(User.username == GUEST)):
        db.add(User(username=GUEST, password_hash=hash_password(secrets.token_urlsafe(32)), is_guest=True))
        db.commit()


def user_dict(u: User) -> dict:
    return {"id": u.id, "username": u.username, "is_guest": u.is_guest}


def _session(u: User) -> dict:
    return {"token": make_token(u.id, u.is_guest), "user": user_dict(u)}


@router.get("/status")
def status(db: Session = Depends(get_db)):
    cfg = get_config()
    total = db.scalar(select(func.count(User.id))) or 0
    return {"registration_open": bool(cfg.registration_code) and total < cfg.max_accounts, "slots_used": total,
            "slots_total": cfg.max_accounts}


@router.post("/register")
def register(body: Register, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, "register", 5, 300)
    cfg = get_config()
    if not cfg.registration_code or not secrets.compare_digest(body.code.encode(), cfg.registration_code.encode()):
        raise HTTPException(403, "Invalid registration code")
    if body.username == GUEST:
        raise HTTPException(400, "That username is reserved")
    if (db.scalar(select(func.count(User.id))) or 0) >= cfg.max_accounts:
        raise HTTPException(403, "Account limit reached (2 members + 1 guest)")
    if db.scalar(select(User.id).where(User.username == body.username)):
        raise HTTPException(409, "Username already taken")
    u = User(username=body.username, password_hash=hash_password(body.password), last_login_at=utcnow())
    db.add(u)
    db.commit()
    return _session(u)


@router.post("/login")
def login(body: Creds, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, "login", 8, 60)
    u = db.scalar(select(User).where(User.username == body.username))
    if not u or u.is_guest or not verify_password(body.password, u.password_hash):
        raise HTTPException(401, "Wrong username or password")
    u.last_login_at = utcnow()
    db.commit()
    return _session(u)


@router.post("/guest")
def guest(request: Request, db: Session = Depends(get_db)):
    rate_limit(request, "guest", 20, 60)
    ensure_guest(db)
    return _session(db.scalar(select(User).where(User.username == GUEST)))


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_dict(user)
