"""Market data access. Shared by the API server and the Kaggle training kernel."""
import time

import pandas as pd
import requests

TF_MS = {
    "15m": 900_000, "30m": 1_800_000, "1h": 3_600_000,
    "2h": 7_200_000, "4h": 14_400_000, "1d": 86_400_000,
}
DEFAULT_BASES = ["https://data-api.binance.vision", "https://api.binance.com"]
_COLS = ["open_ms", "open", "high", "low", "close", "volume", "close_ms", "qv", "n", "tb", "tq", "ig"]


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
    df["close_ms"] = df["close_ms"].astype("int64")
    df.index = pd.to_datetime(df["open_ms"], unit="ms", utc=True)
    return df[["open_ms", "open", "high", "low", "close", "volume"]]


def fetch_klines(symbol: str, interval: str, limit: int = 1000, start_ms: int | None = None,
                 bases: list[str] | None = None) -> pd.DataFrame:
    params: dict = {"symbol": symbol.upper(), "interval": interval, "limit": min(limit, 1000)}
    if start_ms is not None:
        params["startTime"] = int(start_ms)
    rows = _get("/api/v3/klines", params, bases or DEFAULT_BASES)
    if not rows:
        return pd.DataFrame(columns=["open_ms", "open", "high", "low", "close", "volume"])
    return _frame(rows)


def drop_unclosed(df: pd.DataFrame, interval: str) -> pd.DataFrame:
    now_ms = int(time.time() * 1000)
    return df[df["open_ms"] + TF_MS[interval] <= now_ms]


def fetch_history(symbol: str, interval: str, bars: int, bases: list[str] | None = None) -> pd.DataFrame:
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
