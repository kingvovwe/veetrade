import gzip, hashlib, json, os, sys
from pathlib import Path

os.environ.update(DATABASE_URL="sqlite:///./test_tmp.db", JWT_SECRET="x" * 40, REGISTRATION_CODE="letmein",
                  ENABLE_SCHEDULER="false", ENVIRONMENT="development")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.db import Base, SessionLocal, engine
from app.main import app
from app.models import TrainingRun
from app.quant.inference import Bundle
from app.quant.train import train_from_frames
from app.services import signals as sigsvc


def synth(n, seed):
    rng = np.random.default_rng(seed)
    r = rng.normal(0, 0.01, n)
    c = 100 * np.exp(np.cumsum(r))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) * 1.002
    l = np.minimum(o, c) * 0.998
    end = pd.Timestamp.now(tz="UTC").floor("h") - pd.Timedelta(hours=1)
    idx = pd.date_range(end=end, periods=n, freq="h")
    return pd.DataFrame({"open_ms": ((idx - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(milliseconds=1)).to_numpy().astype("int64"), "open": o, "high": h, "low": l, "close": c,
                         "volume": rng.lognormal(5, .4, n)}, index=idx)


@pytest.fixture(scope="module")
def client():
    Path("test_tmp.db").unlink(missing_ok=True)
    with TestClient(app) as c:
        yield c
    engine.dispose()
    Path("test_tmp.db").unlink(missing_ok=True)


def hdr(t): return {"Authorization": f"Bearer {t}"}


def test_account_cap_and_guest(client):
    assert client.post("/api/auth/register", json={"username": "ann", "password": "longpassword1", "code": "bad"}).status_code == 403
    a = client.post("/api/auth/register", json={"username": "ann", "password": "longpassword1", "code": "letmein"})
    assert a.status_code == 200
    b = client.post("/api/auth/register", json={"username": "bob", "password": "longpassword1", "code": "letmein"})
    assert b.status_code == 200  # guest + ann + bob = the 3 allowed accounts
    c = client.post("/api/auth/register", json={"username": "cat", "password": "longpassword1", "code": "letmein"})
    assert c.status_code == 403
    g = client.post("/api/auth/guest").json()
    assert g["user"]["is_guest"]
    assert client.put("/api/settings", json={"symbols": ["BTCUSDT"]}, headers=hdr(g["token"])).status_code == 403
    assert client.get("/api/signals", headers=hdr(g["token"])).status_code == 200
    assert client.get("/api/signals").status_code == 401
    assert client.post("/api/auth/login", json={"username": "guest", "password": "x"}).status_code == 401


def test_training_callback_scan_and_outcome(client, monkeypatch):
    frames = {"AAAUSDT": synth(9000, 1), "BBBUSDT": synth(9000, 2)}
    bundle, metrics = train_from_frames(frames, "1h", log=lambda *_: None)
    for s in bundle["sides"].values():           # force-enable so the scan path is exercised
        s["enabled"], s["threshold"] = True, 0.0
    raw = Bundle.to_bytes(bundle)

    token = "tok123"
    with SessionLocal() as db:
        run = TrainingRun(status="running", symbols=["AAAUSDT"], timeframe="1h", bars=9000,
                          token_hash=hashlib.sha256(token.encode()).hexdigest())
        db.add(run); db.commit(); rid = run.id
    bad = client.post(f"/api/internal/training/{rid}/complete", data={"metrics": json.dumps(metrics)},
                      files={"model": ("m.gz", raw)}, headers={"X-Run-Token": "nope"})
    assert bad.status_code == 403
    ok = client.post(f"/api/internal/training/{rid}/complete", data={"metrics": json.dumps(metrics)},
                     files={"model": ("m.gz", raw)}, headers={"X-Run-Token": token})
    assert ok.status_code == 200, ok.text
    again = client.post(f"/api/internal/training/{rid}/complete", data={"metrics": json.dumps(metrics)},
                        files={"model": ("m.gz", raw)}, headers={"X-Run-Token": token})
    assert again.status_code == 403  # single use

    tok = client.post("/api/auth/login", json={"username": "ann", "password": "longpassword1"}).json()["token"]
    models = client.get("/api/models", headers=hdr(tok)).json()
    assert models[0]["status"] == "rejected" and not models[0]["is_active"]  # random data must not auto-activate
    assert client.post(f"/api/models/{models[0]['id']}/activate", headers=hdr(tok)).status_code == 200

    df = frames["AAAUSDT"]
    monkeypatch.setattr(sigsvc, "fetch_klines", lambda sym, tf, limit=1000, start_ms=None, bases=None:
                        df.copy() if start_ms is None else df[df["open_ms"] >= start_ms].copy())
    with SessionLocal() as db:
        from app.models import AppSettings
        db.get(AppSettings, 1).symbols = ["AAAUSDT"]; db.commit()
        res = sigsvc.scan(db, force=True)
        assert res["created"] == 1
        fetches = []
        orig = sigsvc.fetch_klines
        monkeypatch.setattr(sigsvc, "fetch_klines", lambda *a, **k: (fetches.append(1), orig(*a, **k))[1])
        sigsvc.scan(db); sigsvc.scan(db)
        assert fetches == [], "no data requests until the next candle closes (protects free API credits)"
        monkeypatch.setattr(sigsvc, "fetch_klines", orig)
        # fabricate future candles that hit TP/SL to test outcome evaluation
        last = df.iloc[-1]
        sig = db.query(sigsvc.Signal).first()
        fut = pd.DataFrame({"open_ms": [int(last.open_ms) + 3_600_000], "open": [last.close], "high": [sig.take_profit * 1.01 if sig.side == "long" else sig.entry],
                            "low": [sig.entry if sig.side == "long" else sig.take_profit * 0.99], "close": [last.close], "volume": [1.0]})
        fut.index = pd.to_datetime(fut["open_ms"], unit="ms", utc=True)
        monkeypatch.setattr(sigsvc, "drop_unclosed", lambda d, tf: d)
        monkeypatch.setattr(sigsvc, "fetch_klines", lambda *a, **k: fut)
        assert sigsvc.evaluate_open(db) == 1
        db.refresh(sig)
        assert sig.status == "tp_hit" and sig.realized_r == pytest.approx(1.5, rel=1e-6)
    s = client.get("/api/analytics/summary", headers=hdr(tok)).json()
    assert s["closed"]["n"] == 1 and s["closed"]["win_rate"] == 1.0
    n = client.get("/api/notifications", headers=hdr(tok)).json()
    assert n["unread"] >= 2
    client.post("/api/notifications/read-all", headers=hdr(tok))
    assert client.get("/api/notifications", headers=hdr(tok)).json()["unread"] == 0
