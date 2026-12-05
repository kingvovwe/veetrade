import CloudUploadIcon from "@mui/icons-material/CloudUpload";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import ErrorOutlineIcon from "@mui/icons-material/ErrorOutline";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api/client";
import type { ModelVersion, SideMetrics, TrainingRun } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Empty, ErrorNote, PageTitle } from "../components/ui";
import { ago, pct, rfmt } from "../lib";

function SideCard({ name, m }: { name: string; m: SideMetrics }) {
  return (
    <div className="border border-line rounded-md p-3">
      <p className="font-medium flex items-center gap-1.5">
        {m.enabled ? <CheckCircleIcon fontSize="small" className="text-long" /> : <ErrorOutlineIcon fontSize="small" className="text-short" />}
        {name} {m.enabled ? "is enabled" : "is switched off"}
      </p>
      <p className="muted mt-1">Ranking quality (AUC) {m.auc.toFixed(3)} · bar {pct(m.threshold)} · {m.trades_at_threshold} out-of-sample signals
        · hit rate {pct(m.win_rate_at_threshold)} · net {rfmt(m.ev_r_net)} ± {m.ev_se.toFixed(2)}</p>
    </div>
  );
}

export default function Models() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const cfg = useQuery({ queryKey: ["train-cfg"], queryFn: () => api<{ kaggle_configured: boolean; timeframes: string[] }>("/api/training/config") });
  const runs = useQuery({ queryKey: ["runs"], queryFn: () => api<TrainingRun[]>("/api/training"),
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === "running" || r.status === "queued") ? 10_000 : 60_000) });
  const models = useQuery({ queryKey: ["models"], queryFn: () => api<ModelVersion[]>("/api/models"), refetchInterval: 30_000 });
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api<{ symbols: string[] }>("/api/settings") });
  const [tf, setTf] = useState("1h"); const [bars, setBars] = useState(20000);
  const start = useMutation({ mutationFn: () => api<TrainingRun>("/api/training/start", { method: "POST", json: { symbols: settings.data?.symbols, timeframe: tf, bars } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["runs"] }) });
  const activate = useMutation({ mutationFn: (id: number) => api(`/api/models/${id}/activate`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["models"] }) });
  const running = runs.data?.find((r) => r.status === "running" || r.status === "queued");
  const guest = !!user?.is_guest;

  return (
    <>
      <PageTitle>Models</PageTitle>
      <section className="card p-5 mb-6">
        <h2 className="font-semibold">Train a new model on Kaggle</h2>
        <p className="muted mt-1 max-w-2xl">Downloads recent candles for your watchlist, learns from the older part, and is graded on the newest part it never saw. A model is only switched on if it beats zero with statistical confidence after estimated trading costs. Most runs will not clear that bar, and that is the check doing its job.</p>
        {!cfg.data?.kaggle_configured && <p className="text-sm text-short mt-3">Kaggle isn't configured on the server yet. Set KAGGLE_USERNAME, KAGGLE_KEY and PUBLIC_BACKEND_URL.</p>}
        <div className="flex flex-wrap items-end gap-3 mt-4">
          <label className="grid gap-1 text-sm">Timeframe
            <select className="input !w-28" value={tf} onChange={(e) => setTf(e.target.value)}>{cfg.data?.timeframes.map((t) => <option key={t}>{t}</option>)}</select>
          </label>
          <label className="grid gap-1 text-sm">History (candles per market)
            <input className="input !w-36" type="number" min={5000} max={60000} step={1000} value={bars} onChange={(e) => setBars(+e.target.value)} />
          </label>
          <button className="btn" disabled={guest || !cfg.data?.kaggle_configured || !!running || start.isPending || !settings.data} onClick={() => start.mutate()}>
            <CloudUploadIcon fontSize="small" /> {running ? "Training in progress…" : start.isPending ? "Starting…" : "Start training"}
          </button>
        </div>
        {guest && <p className="muted mt-2">Guests can't start training.</p>}
        <p className="muted mt-2">Trains on: {settings.data?.symbols.join(", ")}. Takes roughly 5 to 15 minutes.</p>
        <ErrorNote error={start.error} />
      </section>

      <h2 className="font-semibold mb-3">Training runs</h2>
      <div className="card mb-8 divide-y divide-line">
        {runs.data?.length ? runs.data.slice(0, 6).map((r) => (
          <div key={r.id} className="p-3 flex flex-wrap items-center justify-between gap-2 text-sm">
            <span>Run #{r.id} · {r.timeframe} · {r.symbols.join(", ")}</span>
            <span className={r.status === "failed" ? "text-short" : r.status === "completed" ? "text-long" : "text-amber"}>
              {r.status === "completed" ? (r.passed ? "Passed, activated" : "Finished, rejected") : r.status === "failed" ? "Failed" : "Running"} · {ago(r.created_at)}
            </span>
            {r.error && <p className="w-full muted whitespace-pre-wrap break-words max-h-24 overflow-auto">{r.error}</p>}
          </div>
        )) : <p className="p-4 muted">No runs yet.</p>}
      </div>

      <h2 className="font-semibold mb-3">Model versions</h2>
      <div className="grid gap-3">
        {models.data?.length ? models.data.map((m) => (
          <article key={m.id} className="card p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-semibold">Model #{m.id} <span className="muted font-normal">{m.timeframe} · {m.symbols.join(", ")} · {ago(m.created_at)}</span></h3>
              {m.is_active ? <span className="text-xs px-2 py-0.5 rounded-full bg-long text-white">Active</span> :
                <button className="btn btn-ghost !h-9" disabled={guest || activate.isPending} onClick={() => {
                  if (m.status === "ready" || window.confirm("This model did NOT pass the out-of-sample checks. Its odds are not trustworthy. Activate anyway?")) activate.mutate(m.id);
                }}>{m.status === "ready" ? "Activate" : "Activate anyway"}</button>}
            </div>
            <div className="grid md:grid-cols-2 gap-3 mt-3"><SideCard name="Long" m={m.metrics.long} /><SideCard name="Short" m={m.metrics.short} /></div>
            <p className="muted mt-2">Graded on {m.metrics.rows.test.toLocaleString()} unseen candles ({new Date(m.metrics.test_period.from).toLocaleDateString()} to {new Date(m.metrics.test_period.to).toLocaleDateString()}).</p>
          </article>
        )) : <Empty title="No models yet">Start a training run above. The first one needs the Kaggle credentials set on the server.</Empty>}
      </div>
      <ErrorNote error={activate.error} />
    </>
  );
}
