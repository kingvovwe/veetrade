"""Market data access. Shared by the API server and the Kaggle training kernel.

Crypto (BTCUSDT) comes from Binance. Gold, silver, forex and other markets (XAU/USD, EUR/USD)
come from Twelve Data (free key: 8 requests/minute, 800/day)."""
import re
import threading
import time
from collections import deque
from datetime import datetime, timezone

import pandas as pd
import requests

TF_MS = {
    "15m": 900_000, "30m": 1_800_000, "1h": 3_600_000,
    "2h": 7_200_000, "4h": 14_400_000, "1d": 86_400_000,
}
TD_INTERVAL = {"15m": "15min", "30m": "30min", "1h": "1h", "2h": "2h", "4h": "4h", "1d": "1day"}
FX_CODES = {"XAU", "XAG", "XPT", "XPD", "USD", "EUR", "GBP", "JPY", "CHF", "AUD", "NZD", "CAD", "CNH"}
DEFAULT_BASES = ["https://data-api.binance.vision", "https://api.binance.com"]
TD_URL = "https://api.twelvedata.com/time_series"
_COLS = ["open_ms", "open", "high", "low", "close", "volume", "close_ms", "qv", "n", "tb", "tq", "ig"]
OUT_COLS = ["open_ms", "open", "high", "low", "close", "volume"]

_TD_KEY = ""
_td_calls: deque = deque()
_td_lock = threading.Lock()


def set_twelvedata_key(key: str | None) -> None:
    global _TD_KEY
    _TD_KEY = key or ""


def has_twelvedata_key() -> bool:
    return bool(_TD_KEY)


def normalize_symbol(raw: str) -> str:
    """'xauusd' -> 'XAU/USD', 'eur/usd' -> 'EUR/USD', 'btcusdt' -> 'BTCUSDT'."""
    s = raw.strip().upper().replace(" ", "")
    if "/" in s:
        return s
    if len(s) == 6 and s[:3] in FX_CODES and s[3:] in FX_CODES:
        return f"{s[:3]}/{s[3:]}"
    return s


def valid_symbol(s: str) -> bool:
    return bool(re.fullmatch(r"[A-Z0-9]{2,15}(/[A-Z0-9]{2,10})?", s))


def asset_class(symbol: str) -> str:
    return "markets" if "/" in symbol else "crypto"


# ---------------------------------------------------------------- Binance
def _get(path: str, params: dict, bases: list[str]):
    last: Exception | None = None
    for base in bases:
        for attempt in range(3):
            try:
                r = requests.get(base + path, params=params, timeout=20)
                if r.status_code in (418, 429):
                    time.sleep(2 * (attempt + 1))
                    continue
                if r.status_code in (403, 451):  # geo-blocked: try the next mirror
                    last = RuntimeError(f"{base} returned {r.status_code}")
                    break
                r.raise_for_status()
                return r.json()
            except requests.RequestException as e:
                last = e
                time.sleep(1 + attempt)
    raise RuntimeError(f"market data unavailable: {last}")


def _frame(rows: list) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=_COLS)
    for c in ("open", "high", "low", "close", "volume"):
        df[c] = df[c].astype(float)
    df["open_ms"] = df["open_ms"].astype("int64")
    df.index = pd.to_datetime(df["open_ms"], unit="ms", utc=True)
    return df[OUT_COLS]


# ------------------------------------------------------------ Twelve Data
def _td_throttle() -> None:
    """Stay under the free plan's 8 credits/minute."""
    with _td_lock:
        while True:
            now = time.time()
            while _td_calls and now - _td_calls[0] > 60:
                _td_calls.popleft()
            if len(_td_calls) < 7:
                break
            time.sleep(60 - (now - _td_calls[0]) + 0.5)
        _td_calls.append(time.time())


def _td_values(params: dict) -> list[dict]:
    if not _TD_KEY:
        raise RuntimeError("Gold/forex data needs a Twelve Data key (set TWELVEDATA_API_KEY on the server).")
    p = {**params, "apikey": _TD_KEY, "timezone": "UTC", "format": "JSON"}
    last: Exception | None = None
    for attempt in range(3):
        _td_throttle()
        try:
            data = requests.get(TD_URL, params=p, timeout=30).json()
        except (requests.RequestException, ValueError) as e:
            last = e
            time.sleep(2 * (attempt + 1))
            continue
        if isinstance(data, dict) and data.get("status") == "error":
            msg = str(data.get("message", "error"))
            if data.get("code") == 429:
                last = RuntimeError(msg)
                time.sleep(30)
                continue
            if "no data" in msg.lower():
                return []
            raise RuntimeError(f"Twelve Data: {msg}")
        return data.get("values", []) if isinstance(data, dict) else []
    raise RuntimeError(f"Twelve Data unavailable: {last}")


def _td_frame(values: list[dict]) -> pd.DataFrame:
    if not values:
        return pd.DataFrame(columns=OUT_COLS)
    df = pd.DataFrame(values)
    idx = pd.DatetimeIndex(pd.to_datetime(df["datetime"], utc=True))
    vol = pd.to_numeric(df["volume"], errors="coerce").fillna(0.0).to_numpy() if "volume" in df else 0.0
    out = pd.DataFrame({
        "open": df["open"].astype(float).to_numpy(), "high": df["high"].astype(float).to_numpy(),
        "low": df["low"].astype(float).to_numpy(), "close": df["close"].astype(float).to_numpy(),
        "volume": vol,
    }, index=idx)
    out.insert(0, "open_ms", ((idx - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(milliseconds=1)).to_numpy().astype("int64"))
    out = out[~out.index.duplicated(keep="last")].sort_index()
    return out[OUT_COLS]


def _fmt_ms(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _history_td(symbol: str, interval: str, bars: int) -> pd.DataFrame:
    frames, total, end = [], 0, None
    while total < bars:
        params = {"symbol": symbol, "interval": TD_INTERVAL[interval], "outputsize": 5000}
        if end:
            params["end_date"] = end
        df = _td_frame(_td_values(params))
        if df.empty:
            break
        frames.append(df)
        total += len(df)
        nxt = (df.index.min() - pd.Timedelta(seconds=1)).strftime("%Y-%m-%d %H:%M:%S")
        if len(df) < 5000 or nxt == end:
            break
        end = nxt
    if not frames:
        raise RuntimeError(f"no data for {symbol}")
    out = pd.concat(frames)
    out = out[~out.index.duplicated(keep="last")].sort_index()
    return out.tail(bars)


# ----------------------------------------------------------------- public
def fetch_klines(symbol: str, interval: str, limit: int = 1000, start_ms: int | None = None,
                 bases: list[str] | None = None) -> pd.DataFrame:
    if asset_class(symbol) == "markets":
        params: dict = {"symbol": symbol, "interval": TD_INTERVAL[interval], "outputsize": min(limit, 5000)}
        if start_ms is not None:
            params["start_date"] = _fmt_ms(int(start_ms))
        return _td_frame(_td_values(params))
    params = {"symbol": symbol.upper(), "interval": interval, "limit": min(limit, 1000)}
    if start_ms is not None:
        params["startTime"] = int(start_ms)
    rows = _get("/api/v3/klines", params, bases or DEFAULT_BASES)
    if not rows:
        return pd.DataFrame(columns=OUT_COLS)
    return _frame(rows)


def drop_unclosed(df: pd.DataFrame, interval: str) -> pd.DataFrame:
    now_ms = int(time.time() * 1000)
    return df[df["open_ms"] + TF_MS[interval] <= now_ms]


def fetch_history(symbol: str, interval: str, bars: int, bases: list[str] | None = None) -> pd.DataFrame:
    if asset_class(symbol) == "markets":
        return drop_unclosed(_history_td(symbol, interval, bars), interval)
    step = TF_MS[interval]
    start = int(time.time() * 1000) - bars * step
    parts: list[pd.DataFrame] = []
    while True:
        df = fetch_klines(symbol, interval, 1000, start, bases)
        if df.empty:
            break
        parts.append(df)
        nxt = int(df["open_ms"].iloc[-1]) + step
        if len(df) < 1000 or nxt > time.time() * 1000:
            break
        start = nxt
        time.sleep(0.15)
    if not parts:
        raise RuntimeError(f"no data for {symbol}")
    out = pd.concat(parts)
    out = out[~out.index.duplicated(keep="last")].sort_index()
    return drop_unclosed(out, interval)
