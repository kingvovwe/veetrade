"""Training pipeline. Runs inside a Kaggle kernel (or locally for tests)."""
import time
from datetime import datetime, timezone

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import brier_score_loss, roc_auc_score

from .data import TF_MS, fetch_history
from .features import DEFAULT_PARAMS, FEATURE_COLS, WARMUP, compute_features
from .labels import triple_barrier

MIN_AUC = 0.53
MIN_TRADES = 50
Z_EDGE = 1.64  # one-sided ~95%: net edge must beat zero by this many standard errors


def build_dataset(frames: dict[str, pd.DataFrame], params: dict) -> pd.DataFrame:
    parts = []
    for sym, df in frames.items():
        f = compute_features(df)
        lab = triple_barrier(df, f["atr"], params["tp_atr"], params["sl_atr"], params["horizon"])
        for side in ("long", "short"):
            f[f"y_{side}"], f[f"r_{side}"] = lab[side]
        f["cost_r"] = (params["cost_bps"] / 1e4) / (params["sl_atr"] * f["atr_pct"])
        f["symbol"] = sym
        parts.append(f.iloc[WARMUP:])
    data = pd.concat(parts).sort_index()
    return data.dropna(subset=FEATURE_COLS + ["y_long", "y_short"])


def _calibration_bins(p: np.ndarray, y: np.ndarray) -> list[dict]:
    edges = [0.0, 0.3, 0.4, 0.5, 0.55, 0.6, 0.65, 0.7, 0.8, 1.01]
    out = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (p >= lo) & (p < hi)
        if m.sum() >= 5:
            out.append({"lo": lo, "hi": min(hi, 1.0), "predicted": float(p[m].mean()),
                        "actual": float(y[m].mean()), "n": int(m.sum())})
    return out


def _fit_side(side: str, tr: pd.DataFrame, va_a: pd.DataFrame, va_b: pd.DataFrame, te: pd.DataFrame, params: dict) -> tuple[dict, dict]:
    ycol, rcol = f"y_{side}", f"r_{side}"
    clf = lgb.LGBMClassifier(
        n_estimators=600, learning_rate=0.03, num_leaves=15, min_child_samples=150,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.7, reg_lambda=5.0,
        objective="binary", verbose=-1, n_jobs=-1, random_state=7,
    )
    clf.fit(tr[FEATURE_COLS], tr[ycol], eval_set=[(va_a[FEATURE_COLS], va_a[ycol])],
            callbacks=[lgb.early_stopping(60, verbose=False)])
    raw_vb = clf.predict_proba(va_b[FEATURE_COLS])[:, 1]
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0).fit(raw_vb, va_b[ycol].to_numpy())
    cal = lambda raw: np.interp(raw, iso.X_thresholds_, iso.y_thresholds_)  # noqa: E731

    p_vb = cal(raw_vb)
    net_vb = (va_b[rcol] - va_b["cost_r"]).to_numpy()
    best_t, best_ev = None, -9.0
    for t in np.arange(0.40, 0.86, 0.01):
        m = p_vb >= t
        if m.sum() >= max(MIN_TRADES, int(0.03 * len(va_b))):
            ev = float(net_vb[m].mean())
            if ev > best_ev:
                best_t, best_ev = float(round(t, 2)), ev
    threshold = best_t if best_t is not None else 0.6

    p_te = cal(clf.predict_proba(te[FEATURE_COLS])[:, 1])
    y_te = te[ycol].to_numpy()
    net_te = (te[rcol] - te["cost_r"]).to_numpy()
    sel = p_te >= threshold
    n_sel = int(sel.sum())
    auc = float(roc_auc_score(y_te, p_te)) if len(set(y_te)) > 1 else 0.5
    ev_te = float(net_te[sel].mean()) if n_sel else 0.0
    ev_se = float(net_te[sel].std(ddof=1) / np.sqrt(n_sel)) if n_sel > 1 else 9.0
    metrics = {
        "auc": auc, "brier": float(brier_score_loss(y_te, p_te)), "base_rate": float(y_te.mean()),
        "n_test": int(len(te)), "threshold": threshold, "trades_at_threshold": n_sel,
        "win_rate_at_threshold": float(y_te[sel].mean()) if n_sel else None,
        "ev_r_net": ev_te, "ev_se": ev_se, "val_ev_r_net": best_ev if best_t is not None else None,
        "calibration": _calibration_bins(p_te, y_te),
        "best_iteration": int(clf.best_iteration_ or clf.n_estimators),
    }
    metrics["enabled"] = bool(auc >= MIN_AUC and n_sel >= MIN_TRADES and ev_te - Z_EDGE * ev_se > 0)
    pack = {"enabled": metrics["enabled"], "threshold": threshold,
            "model": clf.booster_.model_to_string(),
            "iso_x": [float(x) for x in iso.X_thresholds_], "iso_y": [float(y) for y in iso.y_thresholds_]}
    return pack, metrics


def train_from_frames(frames: dict[str, pd.DataFrame], timeframe: str, params: dict | None = None, log=print) -> tuple[dict, dict]:
    params = {**DEFAULT_PARAMS, **(params or {})}
    data = build_dataset(frames, params)
    log(f"dataset rows={len(data)} symbols={list(frames)}")
    if len(data) < 3000:
        raise RuntimeError(f"Not enough data to train safely ({len(data)} rows, need 3000+).")

    ts = data.index
    embargo = pd.Timedelta(milliseconds=TF_MS[timeframe] * params["horizon"])
    c1, c2, c3 = ts.to_series().quantile([0.60, 0.72, 0.85]).tolist()
    tr = data[ts < c1 - embargo]
    va_a = data[(ts >= c1) & (ts < c2 - embargo)]
    va_b = data[(ts >= c2) & (ts < c3 - embargo)]
    te = data[ts >= c3]
    log(f"split train={len(tr)} val_a={len(va_a)} val_b={len(va_b)} test={len(te)}")

    sides, metrics = {}, {}
    for side in ("long", "short"):
        log(f"training {side} model")
        sides[side], metrics[side] = _fit_side(side, tr, va_a, va_b, te, params)
        log(f"{side}: auc={metrics[side]['auc']:.3f} ev_r={metrics[side]['ev_r_net']:.3f} "
            f"trades={metrics[side]['trades_at_threshold']} enabled={metrics[side]['enabled']}")

    metrics["params"] = params
    metrics["passed"] = any(metrics[s]["enabled"] for s in ("long", "short"))
    metrics["rows"] = {"train": len(tr), "val": len(va_a) + len(va_b), "test": len(te)}
    metrics["test_period"] = {"from": te.index.min().isoformat(), "to": te.index.max().isoformat()}
    bundle = {"version": 1, "timeframe": timeframe, "symbols": list(frames), "params": params,
              "feature_cols": FEATURE_COLS, "trained_at": datetime.now(timezone.utc).isoformat(), "sides": sides}
    return bundle, metrics


def run_job(config: dict, log=print) -> tuple[dict, dict]:
    frames = {}
    for sym in config["symbols"]:
        log(f"downloading {sym} {config['timeframe']}")
        frames[sym] = fetch_history(sym, config["timeframe"], int(config["bars"]), config.get("bases"))
        log(f"  {len(frames[sym])} bars")
        time.sleep(0.3)
    return train_from_frames(frames, config["timeframe"], config.get("params"), log)
