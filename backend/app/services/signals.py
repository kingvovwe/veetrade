import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_config
from ..models import AppSettings, ModelVersion, Signal
from ..quant.data import TF_MS, drop_unclosed, fetch_klines
from ..quant.features import MIN_BARS, compute_features, regime
from ..quant.inference import Bundle
from .notify import notify

log = logging.getLogger("signals")
_cache: dict[int, Bundle] = {}
_last_bar: dict = {}     # (symbol, tf) -> open time of the last candle we scored
_next_try: dict = {}     # (symbol, tf) -> epoch seconds before which we don't fetch again
_misses: dict = {}
_eval_next: dict = {}    # signal id -> epoch seconds

SIDE_WORD = {"long": "Buy", "short": "Sell"}
RESULT_WORD = {"tp_hit": "reached its take-profit", "sl_hit": "hit its stop-loss", "expired": "timed out"}


def get_active(db: Session) -> list[tuple[ModelVersion, Bundle]]:
    mvs = db.scalars(select(ModelVersion).where(ModelVersion.is_active.is_(True))).all()
    live = {m.id for m in mvs}
    for k in [k for k in _cache if k not in live]:
        _cache.pop(k)
    out = []
    for mv in mvs:
        if mv.id not in _cache:
            _cache[mv.id] = Bundle.from_bytes(mv.artifact)
        out.append((mv, _cache[mv.id]))
    return out


def reset_cache() -> None:
    _cache.clear()
    _last_bar.clear()
    _next_try.clear()
    _misses.clear()


def _confidence(p: float, thr: float) -> str:
    return "high" if p >= thr + 0.10 else "medium" if p >= thr + 0.04 else "low"


def scan(db: Session, force: bool = False) -> dict:
    """Look for new setups. Only fetches data when a new candle should have closed, which keeps
    free API plans (Twelve Data: 800 requests/day) well within limits."""
    cfg = get_config()
    s = db.get(AppSettings, 1)
    if s.paused and not force:
        return {"created": 0, "note": "paused"}
    active = get_active(db)
    if not active:
        return {"created": 0, "note": "no active model"}
    created = 0
    for mv, bundle in active:
        tf, prm = bundle.timeframe, bundle.params
        step = TF_MS[tf]
        for sym in s.symbols:
            if sym not in bundle.symbols:  # a model only scores markets it was trained on
                continue
            key, now = (sym, tf), time.time()
            if not force and now < _next_try.get(key, 0):
                continue
            try:
                df = drop_unclosed(fetch_klines(sym, tf, MIN_BARS, bases=cfg.market_bases), tf)
            except Exception as e:
                log.warning("fetch %s failed: %s", sym, e)
                _next_try[key] = now + 300
                continue
            if len(df) < 500:
                continue
            last_open = int(df["open_ms"].iloc[-1])
            if not force and _last_bar.get(key) == last_open:
                _misses[key] = _misses.get(key, 0) + 1   # candle not published yet, or market closed
                _next_try[key] = now + (60 if _misses[key] <= 3 else step / 1000)
                continue
            _last_bar[key], _misses[key] = last_open, 0
            _next_try[key] = (last_open + 2 * step) / 1000 + 5   # when the next candle will have closed
            row = compute_features(df).iloc[-1]
            if row[bundle.feature_cols].isna().any():
                continue
            if db.scalar(select(Signal.id).where(Signal.symbol == sym, Signal.status == "open")):
                continue  # one open idea per market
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
            notify(db, "signal", f"{sym}: {SIDE_WORD[side]} idea · {p:.0%} chance",
                   f"Enter near {entry:.6g} · Stop loss {sig.stop_loss:.6g} · Take profit {sig.take_profit:.6g} "
                   f"· {sig.regime} market · {tf} chart", {"signal_id": sig.id})
    return {"created": created}


def evaluate_open(db: Session, force: bool = False) -> int:
    cfg = get_config()
    closed = 0
    for sig in db.scalars(select(Signal).where(Signal.status == "open")).all():
        step = TF_MS[sig.timeframe]
        now = time.time()
        if not force and now < _eval_next.get(sig.id, 0):
            continue
        start = int(sig.bar_time.timestamp() * 1000) + step
        try:
            df = drop_unclosed(fetch_klines(sig.symbol, sig.timeframe, 1000, start, cfg.market_bases), sig.timeframe)
        except Exception as e:
            log.warning("evaluate %s failed: %s", sig.symbol, e)
            _eval_next[sig.id] = now + 300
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
            last_seen = int(df["open_ms"].iloc[-1]) if len(df) else start - step
            nxt = (last_seen + 2 * step) / 1000 + 5
            _eval_next[sig.id] = nxt if nxt > now else now + step / 1000
            continue
        status, px, ms = outcome
        sig.status, sig.exit_price = status, px
        sig.realized_r = sign * (px - sig.entry) / risk
        sig.closed_at = datetime.fromtimestamp((ms + step) / 1000, tz=timezone.utc)
        db.commit()
        _eval_next.pop(sig.id, None)
        closed += 1
        notify(db, "signal_closed", f"{sig.symbol} {SIDE_WORD[sig.side]} idea {RESULT_WORD[status]}",
               f"Result: {sig.realized_r:+.2f}R", {"signal_id": sig.id})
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
