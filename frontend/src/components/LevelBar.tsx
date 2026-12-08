import type { CSSProperties } from "react";
import type { Signal } from "../api/types";
import { fmtPrice } from "../lib";

const RED = "#f1d3dc";
const GREEN = "#cfe9ea";

/** Price ladder: stop loss and take profit at the ends, entry marked, live price as a needle. */
export default function LevelBar({ s, price }: { s: Signal; price?: number | null }) {
  const lo = Math.min(s.stop_loss, s.take_profit);
  const hi = Math.max(s.stop_loss, s.take_profit);
  const pos = (p: number) => `${Math.min(100, Math.max(0, ((p - lo) / (hi - lo)) * 100))}%`;
  const stopOnLeft = s.stop_loss < s.take_profit;
  const [a, b] = stopOnLeft ? [RED, GREEN] : [GREEN, RED];
  const e = pos(s.entry);
  const track: CSSProperties = { background: `linear-gradient(90deg, ${a} 0%, ${a} ${e}, ${b} ${e}, ${b} 100%)` };
  const color = s.side === "long" ? "#0f7f86" : "#b23a62";
  const STOP = { label: "Stop loss", tip: "Get out here if the idea is wrong" };
  const TAKE = { label: "Take profit", tip: "Get out here if the idea works" };
  const left = stopOnLeft ? { ...STOP, v: s.stop_loss } : { ...TAKE, v: s.take_profit };
  const right = stopOnLeft ? { ...TAKE, v: s.take_profit } : { ...STOP, v: s.stop_loss };
  return (
    <div className="w-full" role="img"
      aria-label={`Stop loss ${fmtPrice(s.stop_loss)}, entry ${fmtPrice(s.entry)}, take profit ${fmtPrice(s.take_profit)}`}>
      <div className="relative h-2 rounded-full" style={track}>
        <span className="absolute -top-1 h-4 w-0.5 bg-ink" style={{ left: e }} />
        {price != null && price >= lo && price <= hi && (
          <span className="absolute -top-1.5 h-5 w-1.5 rounded-sm" style={{ left: pos(price), background: color }} title={`Price now: ${fmtPrice(price)}`} />
        )}
      </div>
      <div className="mt-1.5 flex justify-between gap-2 text-xs text-[#5d6b88]">
        <span title={left.tip}>{left.label} {fmtPrice(left.v)}</span>
        <span className="text-ink font-medium" title="Where the idea starts">Start {fmtPrice(s.entry)}</span>
        <span title={right.tip}>{right.label} {fmtPrice(right.v)}</span>
      </div>
    </div>
  );
}
