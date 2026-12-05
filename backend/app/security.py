import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import HTTPException, Request

from .config import get_config

_cfg = get_config()


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt(rounds=12)).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode()[:72], hashed.encode())
    except ValueError:
        return False


def make_token(user_id: int, is_guest: bool) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=_cfg.jwt_expire_minutes)
    return jwt.encode({"sub": str(user_id), "guest": is_guest, "exp": exp}, _cfg.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> dict:
    return jwt.decode(token, _cfg.jwt_secret, algorithms=["HS256"])


_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(request: Request, bucket: str, limit: int = 8, window: int = 60) -> None:
    """In-memory sliding window. Fine for a single-process, two-user app."""
    ip = request.client.host if request.client else "?"
    key = f"{bucket}:{ip}"
    now = time.time()
    q = _hits[key]
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, "Too many attempts. Wait a minute and try again.")
    q.append(now)
