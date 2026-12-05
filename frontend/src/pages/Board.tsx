import RadarIcon from "@mui/icons-material/Radar";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import type { AppSettings, ModelVersion, Signal, Summary } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import SignalRow from "../components/SignalRow";
import { Empty, ErrorNote, PageTitle, Stat } from "../components/ui";
import { pct, rfmt } from "../lib";

export default function Board() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const open = useQuery({ queryKey: ["signals", "open"], queryFn: () => api<Signal[]>("/api/signals?status=open"), refetchInterval: 30_000 });
  const recent = useQuery({ queryKey: ["signals", "closed-recent"], queryFn: () => api<Signal[]>("/api/signals?status=closed&limit=5"), refetchInterval: 60_000 });
  const summary = useQuery({ queryKey: ["summary"], queryFn: () => api<Summary>("/api/analytics/summary") });
  const models = useQuery({ queryKey: ["models"], queryFn: () => api<ModelVersion[]>("/api/models") });
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api<AppSettings>("/api/settings") });
  const symbols = [...new Set((open.data ?? []).map((s) => s.symbol))].join(",");
  const prices = useQuery({ queryKey: ["prices", symbols], enabled: !!symbols, refetchInterval: 30_000,
    queryFn: () => api<Record<string, number | null>>(`/api/market/prices?symbols=${symbols}`) });
  const scan = useMutation({ mutationFn: () => api<{ created: number; note?: string }>("/api/signals/scan", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["signals"] }) });

  const active = models.data?.find((m) => m.is_active);
  const c = summary.data?.closed;

  return (
    <>
      <PageTitle action={!user?.is_guest && (
        <button className="btn" onClick={() => scan.mutate()} disabled={scan.isPending || !active}>
          <RadarIcon fontSize="small" /> {scan.isPending ? "Scanning…" : "Scan now"}
        </button>
      )}>Board</PageTitle>
      <ErrorNote error={scan.error} />
      {scan.data && <p className="muted mb-3">{scan.data.created ? `${scan.data.created} new signal${scan.data.created > 1 ? "s" : ""}.` : `Nothing qualifies right now${scan.data.note ? ` (${scan.data.note})` : ""}.`}</p>}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-8">
        <Stat label="Open ideas" value={summary.data?.open ?? "-"} sub={settings.data?.paused ? "Scanning is paused" : `Watching ${settings.data?.symbols.length ?? 0} markets`} />
        <Stat label="Hit rate" value={pct(c?.win_rate)} sub={`${c?.n ?? 0} closed`} />
        <Stat label="Net result" value={rfmt(c?.total_r)} sub="in units of risk" />
        <Stat label="Active model" value={active ? `#${active.id}` : "None"} sub={active ? `${active.timeframe} · trained ${new Date(active.created_at).toLocaleDateString()}` : "Train one in Models"} />
      </div>

      <h2 className="font-semibold mb-3">Open now</h2>
      <div className="grid gap-3 mb-8">
        {open.data?.length ? open.data.map((s) => <SignalRow key={s.id} s={s} price={prices.data?.[s.symbol]} />) :
          <Empty title={active ? "No open signals" : "No model is active yet"}>
            {active ? "The scanner checks each new closed candle and only speaks up when the odds clear the model's bar. Quiet is normal."
              : "Signals need a trained model. Open Models and start a training run on Kaggle."}
          </Empty>}
      </div>

      {!!recent.data?.length && (<>
        <h2 className="font-semibold mb-3">Recently closed</h2>
        <div className="grid gap-3">{recent.data.map((s) => <SignalRow key={s.id} s={s} />)}</div>
      </>)}
    </>
  );
}
