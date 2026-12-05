import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_config
from ..models import AppSettings, ModelVersion, Signal, utcnow
from ..quant.data import TF_MS, drop_unclosed, fetch_klines
from ..quant.features import MIN_BARS, compute_features, regime
from ..quant.inference import Bundle
from .notify import notify

log = logging.getLogger("signals")
_cache: dict = {"id": None, "bundle": None}
_last_bar: dict = {}


def get_active(db: Session) -> tuple[ModelVersion | None, Bundle | None]:
    mv = db.scalar(select(ModelVersion).where(ModelVersion.is_active.is_(True)))
    if not mv:
        return None, None
    if _cache["id"] != mv.id:
        _cache.update(id=mv.id, bundle=Bundle.from_bytes(mv.artifact))
    return mv, _cache["bundle"]


def reset_cache() -> None:
    _cache.update(id=None, bundle=None)
    _last_bar.clear()


def _confidence(p: float, thr: float) -> str:
    return "high" if p >= thr + 0.10 else "medium" if p >= thr + 0.04 else "low"


def scan(db: Session, force: bool = False) -> dict:
    cfg = get_config()
    s = db.get(AppSettings, 1)
    if s.paused and not force:
        return {"created": 0, "note": "paused"}
    mv, bundle = get_active(db)
    if not bundle:
        return {"created": 0, "note": "no active model"}
    tf, prm = bundle.timeframe, bundle.params
    created = 0
    for sym in s.symbols:
        try:
            df = drop_unclosed(fetch_klines(sym, tf, MIN_BARS, bases=cfg.market_bases), tf)
        except Exception as e:  # network / rate limit: skip this symbol this round
            log.warning("fetch %s failed: %s", sym, e)
            continue
        if len(df) < 500:
            continue
        last_open = int(df["open_ms"].iloc[-1])
        if not force and _last_bar.get((sym, tf)) == last_open:
            continue
        _last_bar[(sym, tf)] = last_open
        feats = compute_features(df)
        row = feats.iloc[-1]
        if row[bundle.feature_cols].isna().any():
            continue
        if db.scalar(select(Signal.id).where(Signal.symbol == sym, Signal.status == "open")):
            continue  # one open idea per symbol
        probs = bundle.predict(row)
        rr = prm["tp_atr"] / prm["sl_atr"]
        cost_r = (prm["cost_bps"] / 1e4) / (prm["sl_atr"] * float(row["atr_pct"]))
        best = None
        for side, p in probs.items():
            sd = bundle.sides[side]
            ev = p * rr - (1 - p) - cost_r
            if sd["enabled"] and p >= sd["threshold"] and ev > 0 and (best is None or ev > best[2]):
                best = (side, p, ev, sd["threshold"])
        if not best:
            continue
        side, p, ev, thr = best
        entry, atr = float(df["close"].iloc[-1]), float(row["atr"])
        sign = 1 if side == "long" else -1
        sig = Signal(
            symbol=sym, timeframe=tf, side=side, entry=entry,
            stop_loss=entry - sign * prm["sl_atr"] * atr, take_profit=entry + sign * prm["tp_atr"] * atr,
            risk_reward=rr, probability=p, expected_r=ev, confidence=_confidence(p, thr),
            regime=regime(row), horizon=prm["horizon"], model_version_id=mv.id,
            bar_time=datetime.fromtimestamp(last_open / 1000, tz=timezone.utc),
            context={k: round(float(row[k]), 3) for k in ("rsi_14", "adx", "atr_ratio", "ema20_50", "vol_z")},
        )
        db.add(sig)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        created += 1
        notify(db, "signal", f"{sym} {side.upper()} · {p:.0%}",
               f"Entry {entry:.6g} · SL {sig.stop_loss:.6g} · TP {sig.take_profit:.6g} · {sig.regime} · {tf}",
               {"signal_id": sig.id})
    return {"created": created}


def evaluate_open(db: Session) -> int:
    cfg = get_config()
    closed = 0
    for sig in db.scalars(select(Signal).where(Signal.status == "open")).all():
        step = TF_MS[sig.timeframe]
        start = int(sig.bar_time.timestamp() * 1000) + step
        try:
            df = drop_unclosed(fetch_klines(sig.symbol, sig.timeframe, 1000, start, cfg.market_bases), sig.timeframe)
        except Exception as e:
            log.warning("evaluate %s failed: %s", sig.symbol, e)
            continue
        sign = 1 if sig.side == "long" else -1
        risk = abs(sig.entry - sig.stop_loss)
        outcome = None
        for i, (ms, hi, lo, cl) in enumerate(zip(df["open_ms"], df["high"], df["low"], df["close"])):
            hit_sl = lo <= sig.stop_loss if sign > 0 else hi >= sig.stop_loss
            hit_tp = hi >= sig.take_profit if sign > 0 else lo <= sig.take_profit
            if hit_sl:
                outcome = ("sl_hit", sig.stop_loss, ms)
            elif hit_tp:
                outcome = ("tp_hit", sig.take_profit, ms)
            elif i + 1 >= sig.horizon:
                outcome = ("expired", float(cl), ms)
            if outcome:
                break
        if not outcome:
            continue
        status, px, ms = outcome
        sig.status, sig.exit_price = status, px
        sig.realized_r = sign * (px - sig.entry) / risk
        sig.closed_at = datetime.fromtimestamp((ms + step) / 1000, tz=timezone.utc)
        db.commit()
        closed += 1
        notify(db, "signal_closed", f"{sig.symbol} {sig.side.upper()} {status.replace('_', ' ')}",
               f"{sig.realized_r:+.2f}R", {"signal_id": sig.id}, telegram=True)
    return closed


def signal_dict(s: Signal) -> dict:
    return {
        "id": s.id, "symbol": s.symbol, "timeframe": s.timeframe, "side": s.side, "entry": s.entry,
        "stop_loss": s.stop_loss, "take_profit": s.take_profit, "risk_reward": s.risk_reward,
        "probability": s.probability, "expected_r": s.expected_r, "confidence": s.confidence,
        "regime": s.regime, "context": s.context, "status": s.status, "horizon": s.horizon,
        "bar_time": s.bar_time.isoformat(), "generated_at": s.generated_at.isoformat(),
        "expires_at": (s.bar_time + timedelta(milliseconds=TF_MS[s.timeframe] * (s.horizon + 1))).isoformat(),
        "closed_at": s.closed_at.isoformat() if s.closed_at else None,
        "exit_price": s.exit_price, "realized_r": s.realized_r, "model_version_id": s.model_version_id,
    }
