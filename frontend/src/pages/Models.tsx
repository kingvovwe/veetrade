import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import CloudUploadIcon from "@mui/icons-material/CloudUpload";
import ErrorOutlineIcon from "@mui/icons-material/ErrorOutline";
import PowerSettingsNewIcon from "@mui/icons-material/PowerSettingsNew";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { AppSettings, ModelVersion, SideMetrics, TrainingConfig, TrainingRun } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Empty, ErrorNote, PageTitle } from "../components/ui";
import { GROUP_LABEL, TF_LABEL, ago, group, pct, rfmt, shortName } from "../lib";

function SideCard({ name, m, rr }: { name: "Buy" | "Sell"; m: SideMetrics; rr: number }) {
  const lower = name.toLowerCase();
  const breakEven = 1 / (1 + rr);
  return (
    <div className="border border-line rounded-md p-3">
      <p className="font-medium flex items-center gap-1.5">
        {m.enabled ? <CheckCircleIcon fontSize="small" className="text-long" /> : <ErrorOutlineIcon fontSize="small" className="text-short" />}
        {name} ideas: {m.enabled ? "reliable" : "not reliable"}
      </p>
      <p className="muted mt-1.5">
        {m.trades_at_threshold === 0
          ? `The AI never found a ${lower} setup it was confident about.`
          : `On recent history it never saw, it would have given ${m.trades_at_threshold.toLocaleString()} ${lower} ideas. ${pct(m.win_rate_at_threshold)} of them won, and about ${pct(breakEven)} must win just to break even. Average result per idea: ${rfmt(m.ev_r_net)}, which ${m.ev_r_net < 0 ? "means a loss over time." : "means a profit over time, if the future behaves like the past."}`}
      </p>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer underline">Technical numbers</summary>
        <p className="muted mt-1">
          Skill score (AUC) {m.auc.toFixed(3)}: 0.50 is pure guessing and this app wants 0.53 or more.
          It only gives an idea when the AI's win chance is at least {pct(m.threshold)}.
          Average result {rfmt(m.ev_r_net)} with a margin of error of ±{m.ev_se.toFixed(2)}R, after estimated trading costs.
        </p>
      </details>
    </div>
  );
}

const runLabel = (r: TrainingRun) =>
  r.status === "completed" ? (r.passed ? "Done: passed, turned on" : "Done: not good enough, left off")
    : r.status === "failed" ? "Failed" : "Training now…";

export default function Models() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const cfg = useQuery({ queryKey: ["train-cfg"], queryFn: () => api<TrainingConfig>("/api/training/config") });
  const runs = useQuery({ queryKey: ["runs"], queryFn: () => api<TrainingRun[]>("/api/training"),
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === "running" || r.status === "queued") ? 10_000 : 60_000) });
  const models = useQuery({ queryKey: ["models"], queryFn: () => api<ModelVersion[]>("/api/models"), refetchInterval: 30_000 });
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api<AppSettings>("/api/settings") });

  const groups = (["crypto", "markets"] as const).filter((g) => settings.data?.symbols.some((s) => group(s) === g));
  const [g, setG] = useState<"crypto" | "markets">("crypto");
  useEffect(() => { if (groups.length && !groups.includes(g)) setG(groups[0]); }, [groups, g]);
  const [tf, setTf] = useState("1h");
  const [bars, setBars] = useState(20000);
  const symbols = (settings.data?.symbols ?? []).filter((s) => group(s) === g);

  const start = useMutation({ mutationFn: () => api<TrainingRun>("/api/training/start", { method: "POST", json: { symbols, timeframe: tf, bars } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["runs"] }) });
  const toggle = useMutation({ mutationFn: ({ id, on }: { id: number; on: boolean }) => api(`/api/models/${id}/${on ? "activate" : "deactivate"}`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["models"] }) });
  const running = runs.data?.find((r) => r.status === "running" || r.status === "queued");
  const guest = !!user?.is_guest;
  const needsKey = g === "markets" && cfg.data && !cfg.data.twelvedata_configured;

  return (
    <>
      <PageTitle>AI models</PageTitle>
      <section className="card p-5 mb-6">
        <h2 className="font-semibold">Train a new AI model</h2>
        <p className="muted mt-1 max-w-2xl">
          The AI studies past prices to learn which setups tended to work. Then it's tested on recent prices it has never seen.
          It's only turned on if it clearly beats guessing after trading costs. Most training runs won't pass, and that's the safety check doing its job.
        </p>
        {!cfg.data?.kaggle_configured && <p className="text-sm text-short mt-3">Training isn't set up on the server yet (Kaggle login missing).</p>}
        <div className="flex flex-wrap items-end gap-3 mt-4">
          <label className="grid gap-1 text-sm">Markets
            <select className="input !w-44" value={g} onChange={(e) => setG(e.target.value as "crypto" | "markets")}>
              {groups.map((x) => <option key={x} value={x}>{GROUP_LABEL[x]}</option>)}
            </select>
          </label>
          <label className="grid gap-1 text-sm">Chart length per price bar
            <select className="input !w-36" value={tf} onChange={(e) => setTf(e.target.value)}>
              {cfg.data?.timeframes.map((t) => <option key={t} value={t}>{TF_LABEL[t] ?? t}</option>)}
            </select>
          </label>
          <label className="grid gap-1 text-sm">How much history
            <select className="input !w-44" value={bars} onChange={(e) => setBars(+e.target.value)}>
              <option value={10000}>Shorter (faster)</option><option value={20000}>Standard</option><option value={40000}>Longer (slower)</option>
            </select>
          </label>
          <button className="btn" disabled={guest || !cfg.data?.kaggle_configured || !!running || start.isPending || !symbols.length || !!needsKey} onClick={() => start.mutate()}>
            <CloudUploadIcon fontSize="small" /> {running ? "Training in progress…" : start.isPending ? "Starting…" : "Train AI model"}
          </button>
        </div>
        <p className="muted mt-2">Will learn from: {symbols.map(shortName).join(", ") || "add markets in Settings first"}. Takes about 5 to 15 minutes, and you can leave this page.</p>
        <p className="muted">A 4-hour chart is usually less noisy than a 1-hour chart, so it's worth trying both.</p>
        {guest && <p className="muted mt-1">Guests can't start training.</p>}
        {needsKey && <p className="text-sm text-short mt-2">Gold and forex need a Twelve Data key on the server (TWELVEDATA_API_KEY).</p>}
        <ErrorNote error={start.error} />
      </section>

      <h2 className="font-semibold mb-3">Training history</h2>
      <div className="card mb-8 divide-y divide-line">
        {runs.data?.length ? runs.data.slice(0, 6).map((r) => (
          <div key={r.id} className="p-3 flex flex-wrap items-center justify-between gap-2 text-sm">
            <span>Run #{r.id} · {r.symbols.map(shortName).join(", ")} · {TF_LABEL[r.timeframe] ?? r.timeframe} chart</span>
            <span className={r.status === "failed" ? "text-short" : r.status === "completed" ? "text-long" : "text-amber"}>{runLabel(r)} · {ago(r.created_at)}</span>
            {r.error && <p className="w-full muted whitespace-pre-wrap break-words max-h-24 overflow-auto">{r.error}</p>}
          </div>
        )) : <p className="p-4 muted">No training yet.</p>}
      </div>

      <h2 className="font-semibold mb-3">Your AI models</h2>
      <div className="grid gap-3">
        {models.data?.length ? models.data.map((m) => {
          const ok = m.status === "ready";
          const rr = m.metrics.params ? m.metrics.params.tp_atr / m.metrics.params.sl_atr : 1.5;
          const names = m.symbols.map(shortName).join(", ");
          return (
            <article key={m.id} className="card p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h3 className="font-semibold">Model #{m.id} <span className="muted font-normal">· {names} · {TF_LABEL[m.timeframe] ?? m.timeframe} chart · {ago(m.created_at)}</span></h3>
                  <p className={`text-sm mt-1 font-medium ${ok ? "text-long" : "text-short"}`}>
                    {ok ? "Passed testing. Safe to turn on." : "Did not pass testing. It wasn't better than guessing, so turning it on is not recommended."}
                  </p>
                </div>
                <span className={`text-xs px-2 py-0.5 rounded-full ${m.is_active ? "bg-long text-white" : "bg-line"}`}>{m.is_active ? "On" : "Off"}</span>
              </div>
              <div className="grid md:grid-cols-2 gap-3 mt-3"><SideCard name="Buy" m={m.metrics.long} rr={rr} /><SideCard name="Sell" m={m.metrics.short} rr={rr} /></div>
              <p className="muted mt-2">Tested on {m.metrics.rows.test.toLocaleString()} price bars ({new Date(m.metrics.test_period.from).toLocaleDateString()} to {new Date(m.metrics.test_period.to).toLocaleDateString()}) that the AI never saw while learning. R means the amount you risk on one idea.</p>
              <div className="flex flex-wrap items-center gap-3 mt-3">
                <button className={m.is_active ? "btn btn-ghost" : "btn"} disabled={guest || toggle.isPending} onClick={() => {
                  if (m.is_active) return toggle.mutate({ id: m.id, on: false });
                  if (ok || window.confirm("This AI did not beat guessing in testing, so its ideas will probably lose money over time. Turn it on anyway?")) toggle.mutate({ id: m.id, on: true });
                }}><PowerSettingsNewIcon fontSize="small" /> {m.is_active ? "Turn off" : ok ? "Turn on" : "Turn on anyway"}</button>
                <p className="muted max-w-xl">{m.is_active
                  ? `On: the app checks ${names} on each new ${TF_LABEL[m.timeframe] ?? m.timeframe} price bar and alerts you to new ideas.`
                  : `Turning on makes the app start watching ${names} and alert you when it spots an idea. It never places trades or touches any money. You can turn it off any time.`}</p>
              </div>
            </article>
          );
        }) : <Empty title="No AI models yet">Train one above. When it finishes, it appears here with a plain-English result.</Empty>}
      </div>
      <ErrorNote error={toggle.error} />
    </>
  );
}
