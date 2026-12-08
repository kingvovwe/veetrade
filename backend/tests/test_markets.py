import os, sys, time
from pathlib import Path

os.environ.update(DATABASE_URL="sqlite:///./test_mk.db", JWT_SECRET="x" * 40, REGISTRATION_CODE="letmein",
                  ENABLE_SCHEDULER="false", ENVIRONMENT="development")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.quant import data
from app.quant.features import FEATURE_COLS, compute_features


def td_payload(n, start="2024-01-01 00:00:00", with_volume=False):
    idx = pd.date_range(start, periods=n, freq="h")
    rng = np.random.default_rng(3)
    c = 2000 + np.cumsum(rng.normal(0, 2, n))
    vals = []
    for t, x in zip(idx[::-1], c[::-1]):        # Twelve Data returns newest first
        d = {"datetime": t.strftime("%Y-%m-%d %H:%M:%S"), "open": f"{x-0.5:.2f}", "high": f"{x+1:.2f}",
             "low": f"{x-1:.2f}", "close": f"{x:.2f}"}
        if with_volume:
            d["volume"] = "100"
        vals.append(d)
    return {"meta": {"symbol": "XAU/USD"}, "values": vals, "status": "ok"}


class FakeResp:
    def __init__(self, payload): self.payload = payload
    def json(self): return self.payload


def test_symbol_helpers():
    assert data.normalize_symbol("xauusd") == "XAU/USD"
    assert data.normalize_symbol(" eur/usd ") == "EUR/USD"
    assert data.normalize_symbol("btcusdt") == "BTCUSDT"
    assert data.asset_class("XAU/USD") == "markets" and data.asset_class("BTCUSDT") == "crypto"
    assert data.valid_symbol("XAU/USD") and not data.valid_symbol("DROP TABLE")


def test_twelvedata_parsing_and_missing_key(monkeypatch):
    data.set_twelvedata_key("")
    with pytest.raises(RuntimeError, match="Twelve Data key"):
        data.fetch_klines("XAU/USD", "1h", 10)
    data.set_twelvedata_key("k")
    calls = []
    def fake_get(url, params=None, timeout=0):
        calls.append(params); return FakeResp(td_payload(50))
    monkeypatch.setattr(data.requests, "get", fake_get)
    df = data.fetch_klines("XAU/USD", "1h", 50)
    assert list(df.columns) == data.OUT_COLS and len(df) == 50
    assert df.index.is_monotonic_increasing and (df["volume"] == 0).all()
    assert df["open_ms"].iloc[0] == int(pd.Timestamp("2024-01-01", tz="UTC").timestamp() * 1000)
    assert calls[0]["interval"] == "1h" and calls[0]["timezone"] == "UTC"


def test_twelvedata_errors_and_pagination(monkeypatch):
    data.set_twelvedata_key("k")
    monkeypatch.setattr(data, "_td_throttle", lambda: None)
    monkeypatch.setattr(data.time, "sleep", lambda *_: None)
    monkeypatch.setattr(data.requests, "get", lambda *a, **k: FakeResp({"status": "error", "code": 401, "message": "apikey invalid"}))
    with pytest.raises(RuntimeError, match="apikey invalid"):
        data.fetch_klines("XAU/USD", "1h", 10)
    pages = [td_payload(5000, "2023-01-01 00:00:00"), td_payload(1200, "2022-11-01 00:00:00"), ]
    seen = []
    def fake_get(url, params=None, timeout=0):
        seen.append(params.get("end_date")); return FakeResp(pages[len(seen) - 1])
    monkeypatch.setattr(data.requests, "get", fake_get)
    out = data._history_td("XAU/USD", "1h", 6000)
    assert len(out) == 6000 and out.index.is_monotonic_increasing and seen[0] is None and seen[1] is not None
    monkeypatch.setattr(data.requests, "get", lambda *a, **k: FakeResp({"status": "error", "code": 400, "message": "No data is available on the specified dates"}))
    assert data._td_values({"symbol": "XAU/USD", "interval": "1h"}) == []


def test_features_survive_missing_volume():
    df = data._td_frame(td_payload(1000)["values"])
    f = compute_features(df)
    assert (f["vol_z"] == 0).all() and (f["vol_trend"] == 0).all()
    assert not f[FEATURE_COLS].iloc[-1].isna().any()


def test_td_throttle_stays_under_limit(monkeypatch):
    sleeps = []
    monkeypatch.setattr(data.time, "sleep", lambda s: (sleeps.append(s), data._td_calls.clear()))
    data._td_calls.clear()
    for _ in range(8):
        data._td_throttle()
    assert sleeps, "8th call within a minute must wait"


@pytest.fixture(scope="module")
def client():
    Path("test_mk.db").unlink(missing_ok=True)
    from app.main import app
    from app.db import engine
    with TestClient(app) as c:
        yield c
    engine.dispose()
    Path("test_mk.db").unlink(missing_ok=True)


def hdr(t): return {"Authorization": f"Bearer {t}"}


def test_settings_training_validation_and_model_coexistence(client, monkeypatch):
    t = client.post("/api/auth/register", json={"username": "ann", "password": "longpassword1", "code": "letmein"}).json()["token"]
    data.set_twelvedata_key("")
    r = client.put("/api/settings", json={"symbols": ["BTCUSDT", "xauusd"]}, headers=hdr(t))
    assert r.status_code == 422 and "Twelve Data" in r.text
    data.set_twelvedata_key("k")
    import app.routers.misc as misc
    monkeypatch.setattr(misc, "fetch_klines", lambda *a, **k: pd.DataFrame({"close": [1.0]}))
    ok = client.put("/api/settings", json={"symbols": ["BTCUSDT", "xauusd"]}, headers=hdr(t))
    assert ok.status_code == 200 and ok.json()["symbols"] == ["BTCUSDT", "XAU/USD"]
    mixed = client.post("/api/training/start", json={"symbols": ["BTCUSDT", "XAU/USD"]}, headers=hdr(t))
    assert mixed.status_code == 422 and "separately" in mixed.text

    from app.db import SessionLocal
    from app.models import ModelVersion
    from app.services.models import activate_model
    with SessionLocal() as db:
        mk = lambda syms: ModelVersion(timeframe="1h", symbols=syms, metrics={}, status="ready", artifact=b"x")
        a, b, c = mk(["BTCUSDT", "ETHUSDT"]), mk(["XAU/USD"]), mk(["BTCUSDT"])
        db.add_all([a, b, c]); db.commit()
        activate_model(db, a); activate_model(db, b)
        assert a.is_active and b.is_active          # crypto + gold run side by side
        activate_model(db, c)
        db.refresh(a)
        assert c.is_active and not a.is_active and b.is_active   # overlapping crypto model replaced
    prices = client.get("/api/market/prices?symbols=btcusdt,xauusd", headers=hdr(t)).json()
    assert set(prices) == {"BTCUSDT", "XAU/USD"}
