import RadarIcon from "@mui/icons-material/Radar";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import type { AppSettings, ModelVersion, Signal, Summary } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import SignalRow from "../components/SignalRow";
import { Empty, ErrorNote, PageTitle, Stat } from "../components/ui";
import { pct, rfmt, shortName } from "../lib";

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
    queryFn: () => api<Record<string, number | null>>(`/api/market/prices?symbols=${encodeURIComponent(symbols)}`) });
  const scan = useMutation({ mutationFn: () => api<{ created: number; note?: string }>("/api/signals/scan", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["signals"] }) });

  const on = (models.data ?? []).filter((m) => m.is_active);
  const watching = [...new Set(on.flatMap((m) => m.symbols))].filter((s) => settings.data?.symbols.includes(s));
  const c = summary.data?.closed;

  return (
    <>
      <PageTitle action={!user?.is_guest && (
        <button className="btn" onClick={() => scan.mutate()} disabled={scan.isPending || !on.length}>
          <RadarIcon fontSize="small" /> {scan.isPending ? "Checking…" : "Check now"}
        </button>
      )}>Board</PageTitle>
      <ErrorNote error={scan.error} />
      {scan.data && <p className="muted mb-3">{scan.data.created ? `${scan.data.created} new idea${scan.data.created > 1 ? "s" : ""} found.` : `No new ideas right now${scan.data.note ? ` (${scan.data.note})` : ""}.`}</p>}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-8">
        <Stat label="Open ideas" value={summary.data?.open ?? "-"} sub={settings.data?.paused ? "Alerts are paused" : "waiting to win or lose"} />
        <Stat label="Win rate" value={pct(c?.win_rate)} sub={`of ${c?.n ?? 0} finished ideas`} />
        <Stat label="Total result" value={rfmt(c?.total_r)} sub="R = the amount you risk per idea" />
        <Stat label="AI models on" value={on.length} sub={watching.length ? `Watching ${watching.map(shortName).join(", ")}` : "Train one on the AI models page"} />
      </div>

      <h2 className="font-semibold mb-3">Open ideas</h2>
      <div className="grid gap-3 mb-8">
        {open.data?.length ? open.data.map((s) => <SignalRow key={s.id} s={s} price={prices.data?.[s.symbol]} />) :
          <Empty title={on.length ? "No open ideas right now" : "No AI model is turned on yet"}>
            {on.length ? "The app checks every time a new price bar closes and only speaks up when the AI is confident enough. Quiet is normal."
              : "Ideas come from an AI model. Open “AI models”, train one, and turn it on once it passes testing."}
          </Empty>}
      </div>

      {!!recent.data?.length && (<>
        <h2 className="font-semibold mb-3">Recently finished</h2>
        <div className="grid gap-3">{recent.data.map((s) => <SignalRow key={s.id} s={s} />)}</div>
      </>)}
    </>
  );
}
