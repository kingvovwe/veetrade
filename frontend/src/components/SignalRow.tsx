import NorthEastIcon from "@mui/icons-material/NorthEast";
import SouthEastIcon from "@mui/icons-material/SouthEast";
import type { Signal } from "../api/types";
import { STATUS_LABEL, ago, pct, rfmt } from "../lib";
import LevelBar from "./LevelBar";

const CONF = { high: "bg-long text-white", medium: "bg-amber text-white", low: "bg-line text-ink" } as const;

export default function SignalRow({ s, price }: { s: Signal; price?: number | null }) {
  const long = s.side === "long";
  const Icon = long ? NorthEastIcon : SouthEastIcon;
  return (
    <article className="card p-4 grid gap-4 md:grid-cols-[210px_1fr_190px] items-center">
      <div className="flex items-center gap-3">
        <span className={`h-10 w-10 rounded-md grid place-items-center text-white ${long ? "bg-long" : "bg-short"}`}>
          <Icon fontSize="small" />
        </span>
        <div>
          <h3 className="font-semibold leading-tight">{s.symbol} <span className="font-normal muted">{s.timeframe}</span></h3>
          <p className="muted">{long ? "Long" : "Short"} · {s.regime} · {ago(s.generated_at)}</p>
        </div>
      </div>
      <LevelBar s={s} price={s.status === "open" ? price : null} />
      <div className="flex md:flex-col md:items-end gap-2 md:gap-1 items-center justify-between">
        <div className="md:text-right">
          <p className="text-lg font-semibold leading-none">{pct(s.probability)}</p>
          <p className="muted">chance target comes first</p>
        </div>
        <div className="flex items-center gap-2">
          <span className={`text-xs px-2 py-0.5 rounded-full ${CONF[s.confidence]}`}>{s.confidence}</span>
          <span className="text-xs">
            {s.status === "open" ? `Expected ${rfmt(s.expected_r)}` : `${STATUS_LABEL[s.status]} ${rfmt(s.realized_r)}`}
          </span>
        </div>
      </div>
    </article>
  );
}
