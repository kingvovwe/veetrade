import { useQuery } from "@tanstack/react-query";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/client";
import type { Agg, Summary } from "../api/types";
import { Empty, PageTitle, Stat } from "../components/ui";
import { SIDE, pct, rfmt, shortName, REGIME } from "../lib";

function Breakdown({ title, rows, label }: { title: string; rows: Record<string, Agg>; label: (k: string) => string }) {
  const entries = Object.entries(rows);
  if (!entries.length) return null;
  return (
    <div className="card overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="text-left font-semibold p-4 pb-2">{title}</caption>
        <thead className="muted"><tr><th className="text-left px-4 py-1 font-normal"> </th><th className="text-right px-4 font-normal">Finished</th><th className="text-right px-4 font-normal">Win rate</th><th className="text-right px-4 font-normal">Average</th><th className="text-right px-4 font-normal">Total</th></tr></thead>
        <tbody>{entries.map(([k, a]) => (
          <tr key={k} className="border-t border-line"><td className="px-4 py-2">{label(k)}</td><td className="px-4 text-right">{a.n}</td><td className="px-4 text-right">{pct(a.win_rate)}</td><td className="px-4 text-right">{rfmt(a.avg_r)}</td><td className="px-4 text-right">{rfmt(a.total_r)}</td></tr>
        ))}</tbody>
      </table>
    </div>
  );
}

export default function Performance() {
  const { data } = useQuery({ queryKey: ["summary"], queryFn: () => api<Summary>("/api/analytics/summary") });
  if (!data) return <PageTitle>Track record</PageTitle>;
  if (!data.closed.n) return <><PageTitle>Track record</PageTitle><Empty title="No finished ideas yet">Each idea is followed until it reaches take-profit, reaches stop-loss, or times out. Results build up here.</Empty></>;
  const cal = data.calibration.map((b) => ({ x: +(b.predicted * 100).toFixed(1), y: +(b.actual * 100).toFixed(1), n: b.n }));
  return (
    <>
      <PageTitle>Track record</PageTitle>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-6">
        <Stat label="Finished ideas" value={data.closed.n} />
        <Stat label="Win rate" value={pct(data.closed.win_rate)} />
        <Stat label="Average per idea" value={rfmt(data.closed.avg_r)} sub="before your own fees" />
        <Stat label="Total" value={rfmt(data.closed.total_r)} />
      </div>
      <div className="grid lg:grid-cols-2 gap-4 mb-6">
        <section className="card p-4">
          <h2 className="font-semibold">Running total</h2>
          <p className="muted">In R, where 1R is the amount you risk on one idea. Going up is good.</p>
          <div className="h-64 mt-3"><ResponsiveContainer><LineChart data={data.equity}>
            <CartesianGrid stroke="#e5e9f1" vertical={false} />
            <XAxis dataKey="t" tickFormatter={(t: string) => new Date(t).toLocaleDateString(undefined, { month: "short", day: "numeric" })} fontSize={12} />
            <YAxis fontSize={12} width={40} /><ReferenceLine y={0} stroke="#16213a" />
            <Tooltip labelFormatter={(t) => new Date(String(t)).toLocaleString()} formatter={(v) => [`${v}R`, "Total"]} />
            <Line type="stepAfter" dataKey="r" stroke="#0f7f86" strokeWidth={2} dot={false} />
          </LineChart></ResponsiveContainer></div>
        </section>
        <section className="card p-4">
          <h2 className="font-semibold">Can you trust the percentages?</h2>
          <p className="muted">When the AI says 70%, did about 70% really win? Dots close to the dashed line mean yes.</p>
          <div className="h-56 mt-2"><ResponsiveContainer><ScatterChart margin={{ left: 0, right: 10, top: 10 }}>
            <CartesianGrid stroke="#e5e9f1" />
            <XAxis type="number" dataKey="x" domain={[30, 90]} unit="%" name="AI said" fontSize={12} />
            <YAxis type="number" dataKey="y" domain={[0, 100]} unit="%" name="Really won" fontSize={12} width={44} />
            <ReferenceLine segment={[{ x: 30, y: 30 }, { x: 90, y: 90 }]} stroke="#8a96ad" strokeDasharray="4 4" />
            <Tooltip formatter={(v, k) => [`${v}%`, String(k)]} />
            <Scatter data={cal} fill="#b23a62" />
          </ScatterChart></ResponsiveContainer></div>
          <p className="muted">Each dot groups ideas with a similar percentage. Small groups are noisy (group sizes: {cal.map((c) => c.n).join(", ")}).</p>
        </section>
      </div>
      <div className="grid lg:grid-cols-3 gap-4">
        <Breakdown title="By market" rows={data.by_symbol} label={shortName} />
        <Breakdown title="Buy vs Sell" rows={data.by_side} label={(k) => SIDE[k as "long" | "short"] ?? k} />
        <Breakdown title="By market mood" rows={data.by_regime} label={(k) => REGIME[k] ?? k} />
      </div>
    </>
  );
}
