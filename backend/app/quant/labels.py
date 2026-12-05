"""Triple-barrier labels: did price reach TP before SL within `horizon` bars?"""
import numpy as np
import pandas as pd


def triple_barrier(df: pd.DataFrame, atr: pd.Series, tp_atr: float, sl_atr: float, horizon: int) -> dict:
    n = len(df)
    close, high, low = df["close"].to_numpy(), df["high"].to_numpy(), df["low"].to_numpy()
    a = atr.to_numpy()
    out = {}
    for side, sign in (("long", 1.0), ("short", -1.0)):
        tp = close + sign * tp_atr * a
        sl = close - sign * sl_atr * a
        label = np.full(n, np.nan)
        r = np.full(n, np.nan)
        resolved = np.zeros(n, dtype=bool)
        for k in range(1, horizon + 1):
            hi = np.full(n, np.nan)
            lo = np.full(n, np.nan)
            hi[: n - k], lo[: n - k] = high[k:], low[k:]
            if sign > 0:
                hit_sl, hit_tp = lo <= sl, hi >= tp
            else:
                hit_sl, hit_tp = hi >= sl, lo <= tp
            new_sl = hit_sl & ~resolved                 # SL wins if both touch in one bar (conservative)
            new_tp = hit_tp & ~hit_sl & ~resolved
            label[new_sl], r[new_sl] = 0, -1.0
            label[new_tp], r[new_tp] = 1, tp_atr / sl_atr
            resolved |= new_sl | new_tp
        idx = np.arange(n)
        full = idx < n - horizon
        exp = ~resolved & full                          # expired: mark to market at horizon close
        end_close = np.full(n, np.nan)
        end_close[: n - horizon] = close[horizon:]
        label[exp] = 0
        r[exp] = sign * (end_close[exp] - close[exp]) / (sl_atr * a[exp])
        label[~full] = np.nan
        r[~full] = np.nan
        label[np.isnan(a)] = np.nan
        r[np.isnan(a)] = np.nan
        out[side] = (label, r)
    return out
