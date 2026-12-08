"""Scale-free features. IDENTICAL code is used for training (Kaggle) and live inference."""
import numpy as np
import pandas as pd

DEFAULT_PARAMS = {"tp_atr": 1.5, "sl_atr": 1.0, "horizon": 24, "cost_bps": 10.0}
WARMUP = 300       # rows to discard in training (indicator warm-up)
MIN_BARS = 1000    # bars fetched at inference so EMA(200) etc. match training


def _rsi(close: pd.Series, n: int) -> pd.Series:
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return (100 - 100 / (1 + up / dn.replace(0, np.nan))).fillna(100)


def compute_features(df: pd.DataFrame) -> pd.DataFrame:
    o, h, l, c, v = df["open"], df["high"], df["low"], df["close"], df["volume"]
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / 14, adjust=False).mean()
    atr_pct = atr / c
    f = pd.DataFrame(index=df.index)
    f["atr"] = atr
    f["atr_pct"] = atr_pct

    for n in (1, 3, 6, 12, 24, 96):
        f[f"ret_{n}"] = (c / c.shift(n) - 1) / atr_pct
    f["rsi_14"] = _rsi(c, 14)
    f["rsi_56"] = _rsi(c, 56)

    ema12, ema26 = c.ewm(span=12, adjust=False).mean(), c.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    f["macd_hist"] = (macd - macd.ewm(span=9, adjust=False).mean()) / atr
    ema20, ema50, ema200 = (c.ewm(span=n, adjust=False).mean() for n in (20, 50, 200))
    f["ema20_dist"] = (c - ema20) / atr
    f["ema50_dist"] = (c - ema50) / atr
    f["ema200_dist"] = (c - ema200) / atr
    f["ema20_50"] = (ema20 - ema50) / atr
    f["ema50_200"] = (ema50 - ema200) / atr

    sma20, sd20 = c.rolling(20).mean(), c.rolling(20).std()
    f["bb_pos"] = (c - sma20) / (2 * sd20)
    f["bb_width"] = 4 * sd20 / sma20
    f["atr_ratio"] = atr / atr.rolling(100).mean()

    up, dn = h.diff(), -l.diff()
    plus_dm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    minus_dm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    pdi = 100 * plus_dm.ewm(alpha=1 / 14, adjust=False).mean() / atr
    mdi = 100 * minus_dm.ewm(alpha=1 / 14, adjust=False).mean() / atr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    f["adx"] = dx.ewm(alpha=1 / 14, adjust=False).mean()
    f["di_diff"] = pdi - mdi

    # Gold/forex feeds often have no volume. Then these two features are a constant 0.
    v = v.fillna(0.0)
    has_vol = float(v.sum()) > 0
    vmean, vstd = v.rolling(48).mean(), v.rolling(48).std()
    f["vol_z"] = (v - vmean) / vstd.replace(0, np.nan) if has_vol else 0.0
    f["vol_trend"] = np.log((v.rolling(6).mean() + 1e-9) / (vmean + 1e-9)) if has_vol else 0.0

    f["body"] = (c - o) / atr
    f["range_atr"] = (h - l) / atr
    f["upper_wick"] = (h - np.maximum(o, c)) / atr
    f["lower_wick"] = (np.minimum(o, c) - l) / atr
    f["dist_hi_50"] = (c - h.rolling(50).max()) / atr
    f["dist_lo_50"] = (c - l.rolling(50).min()) / atr

    lr = np.log(c / prev_c)
    f["rvol_ratio"] = lr.rolling(24).std() / lr.rolling(168).std()
    hr = df.index.hour + df.index.minute / 60
    f["hour_sin"] = np.sin(2 * np.pi * hr / 24)
    f["hour_cos"] = np.cos(2 * np.pi * hr / 24)
    f["dow"] = df.index.dayofweek.astype(float)
    return f.replace([np.inf, -np.inf], np.nan)


FEATURE_COLS = [c for c in compute_features(pd.DataFrame(
    {"open": [1.0] * 3, "high": [1.0] * 3, "low": [1.0] * 3, "close": [1.0] * 3, "volume": [1.0] * 3},
    index=pd.date_range("2020-01-01", periods=3, freq="h", tz="UTC"))).columns if c not in ("atr", "atr_pct")]


def regime(row: pd.Series) -> str:
    if row["atr_ratio"] > 1.6:
        return "high volatility"
    if row["adx"] > 25:
        return "uptrend" if row["ema20_50"] > 0 else "downtrend"
    return "range"
