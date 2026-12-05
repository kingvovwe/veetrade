import { useQuery } from "@tanstack/react-query";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/client";
import type { Agg, Summary } from "../api/types";
import { Empty, PageTitle, Stat } from "../components/ui";
import { pct, rfmt } from "../lib";

function Breakdown({ title, rows }: { title: string; rows: Record<string, Agg> }) {
  const entries = Object.entries(rows);
  if (!entries.length) return null;
  return (
    <div className="card overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="text-left font-semibold p-4 pb-2">{title}</caption>
        <thead className="muted"><tr><th className="text-left px-4 py-1 font-normal">Group</th><th className="text-right px-4 font-normal">Closed</th><th className="text-right px-4 font-normal">Hit rate</th><th className="text-right px-4 font-normal">Avg</th><th className="text-right px-4 font-normal">Total</th></tr></thead>
        <tbody>{entries.map(([k, a]) => (
          <tr key={k} className="border-t border-line"><td className="px-4 py-2 capitalize">{k}</td><td className="px-4 text-right">{a.n}</td><td className="px-4 text-right">{pct(a.win_rate)}</td><td className="px-4 text-right">{rfmt(a.avg_r)}</td><td className="px-4 text-right">{rfmt(a.total_r)}</td></tr>
        ))}</tbody>
      </table>
    </div>
  );
}

export default function Performance() {
  const { data } = useQuery({ queryKey: ["summary"], queryFn: () => api<Summary>("/api/analytics/summary") });
  if (!data) return <PageTitle>Track record</PageTitle>;
  if (!data.closed.n) return <><PageTitle>Track record</PageTitle><Empty title="No closed signals yet">Each signal is closed automatically when it reaches its target, its stop, or runs out of time. Results build up here.</Empty></>;
  const cal = data.calibration.map((b) => ({ x: +(b.predicted * 100).toFixed(1), y: +(b.actual * 100).toFixed(1), n: b.n }));
  return (
    <>
      <PageTitle>Track record</PageTitle>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-6">
        <Stat label="Closed signals" value={data.closed.n} />
        <Stat label="Hit rate" value={pct(data.closed.win_rate)} />
        <Stat label="Average per signal" value={rfmt(data.closed.avg_r)} sub="before your own fees" />
        <Stat label="Total" value={rfmt(data.closed.total_r)} />
      </div>
      <div className="grid lg:grid-cols-2 gap-4 mb-6">
        <section className="card p-4">
          <h2 className="font-semibold">Cumulative result (R)</h2>
          <div className="h-64 mt-3"><ResponsiveContainer><LineChart data={data.equity}>
            <CartesianGrid stroke="#e5e9f1" vertical={false} />
            <XAxis dataKey="t" tickFormatter={(t: string) => new Date(t).toLocaleDateString(undefined, { month: "short", day: "numeric" })} fontSize={12} />
            <YAxis fontSize={12} width={40} /><ReferenceLine y={0} stroke="#16213a" />
            <Tooltip labelFormatter={(t) => new Date(String(t)).toLocaleString()} formatter={(v) => [`${v}R`, "Total"]} />
            <Line type="stepAfter" dataKey="r" stroke="#0f7f86" strokeWidth={2} dot={false} />
          </LineChart></ResponsiveContainer></div>
        </section>
        <section className="card p-4">
          <h2 className="font-semibold">Were the odds honest?</h2>
          <p className="muted">Dots near the diagonal mean “70%” really happened about 70% of the time.</p>
          <div className="h-56 mt-2"><ResponsiveContainer><ScatterChart margin={{ left: 0, right: 10, top: 10 }}>
            <CartesianGrid stroke="#e5e9f1" />
            <XAxis type="number" dataKey="x" domain={[30, 90]} unit="%" name="Predicted" fontSize={12} />
            <YAxis type="number" dataKey="y" domain={[0, 100]} unit="%" name="Actual" fontSize={12} width={44} />
            <ReferenceLine segment={[{ x: 30, y: 30 }, { x: 90, y: 90 }]} stroke="#8a96ad" strokeDasharray="4 4" />
            <Tooltip formatter={(v, k) => [`${v}%`, String(k)]} />
            <Scatter data={cal} fill="#b23a62" />
          </ScatterChart></ResponsiveContainer></div>
          <p className="muted">Each dot groups signals with similar predicted odds. Small groups are noisy: {cal.map((c) => c.n).join(", ")} signals.</p>
        </section>
      </div>
      <div className="grid lg:grid-cols-3 gap-4">
        <Breakdown title="By market" rows={data.by_symbol} />
        <Breakdown title="By direction" rows={data.by_side} />
        <Breakdown title="By market regime" rows={data.by_regime} />
      </div>
    </>
  );
}
