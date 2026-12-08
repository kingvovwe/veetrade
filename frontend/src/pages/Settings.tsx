import AddIcon from "@mui/icons-material/Add";
import CloseIcon from "@mui/icons-material/Close";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { AppSettings } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNote, PageTitle } from "../components/ui";
import { GROUP_LABEL, SUGGESTIONS, group, marketName } from "../lib";

export default function Settings() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["settings"], queryFn: () => api<AppSettings>("/api/settings") });
  const [form, setForm] = useState<AppSettings | null>(null);
  const [sym, setSym] = useState("");
  useEffect(() => { if (data) setForm(data); }, [data]);
  const save = useMutation({ mutationFn: (f: AppSettings) => api<AppSettings>("/api/settings", { method: "PUT", json: f }),
    onSuccess: (d) => { qc.setQueryData(["settings"], d); } });
  if (!form) return <PageTitle>Settings</PageTitle>;
  const ro = !!user?.is_guest;
  const add = (raw: string) => {
    const s = raw.trim().toUpperCase().replace(/\s/g, "");
    if (s && !form.symbols.includes(s)) setForm({ ...form, symbols: [...form.symbols, s] });
    setSym("");
  };

  return (
    <>
      <PageTitle>Settings</PageTitle>
      <div className="grid gap-5 max-w-2xl">
        <section className="card p-5">
          <h2 className="font-semibold">Markets to watch</h2>
          <p className="muted">The markets the app looks at for ideas. Changes apply to everyone using this app.</p>
          <div className="flex flex-wrap gap-2 mt-3">
            {form.symbols.map((s) => (
              <span key={s} className="inline-flex items-center gap-1 bg-paper border border-line rounded-full pl-3 pr-1 h-8 text-sm">{marketName(s)}
                <button disabled={ro || form.symbols.length === 1} aria-label={`Remove ${s}`} className="h-6 w-6 grid place-items-center rounded-full hover:bg-line disabled:opacity-40"
                  onClick={() => setForm({ ...form, symbols: form.symbols.filter((x) => x !== s) })}><CloseIcon sx={{ fontSize: 14 }} /></button>
              </span>
            ))}
          </div>
          {!ro && (<>
            {(["crypto", "markets"] as const).map((g) => {
              const left = SUGGESTIONS[g].filter((s) => !form.symbols.includes(s));
              return left.length ? (
                <div key={g} className="mt-4">
                  <p className="muted mb-1.5">Add {GROUP_LABEL[g].toLowerCase()}</p>
                  <div className="flex flex-wrap gap-2">{left.map((s) => (
                    <button key={s} className="btn btn-ghost !h-8 !px-3" onClick={() => add(s)}><AddIcon sx={{ fontSize: 16 }} /> {marketName(s)}</button>
                  ))}</div>
                </div>
              ) : null;
            })}
            <div className="flex gap-2 mt-4">
              <input className="input !w-52" value={sym} placeholder="Other: e.g. XAGUSD or ADAUSDT" onChange={(e) => setSym(e.target.value.replace(/[^a-zA-Z0-9/]/g, ""))}
                onKeyDown={(e) => e.key === "Enter" && add(sym)} aria-label="Add another market" />
              <button className="btn btn-ghost" onClick={() => add(sym)}><AddIcon fontSize="small" /> Add</button>
            </div>
            {!form.twelvedata_available && form.symbols.concat(sym).some((s) => group(s) === "markets") && (
              <p className="text-sm text-short mt-3">Gold and forex need a free Twelve Data key on the server (TWELVEDATA_API_KEY), or saving will fail.</p>
            )}
            <p className="muted mt-3">Crypto and gold/forex are learned by separate AI models, so train each group on the AI models page.</p>
          </>)}
        </section>
        <section className="card p-5 grid gap-3">
          <label className="flex items-center gap-3 text-sm"><input type="checkbox" className="h-4 w-4" disabled={ro} checked={form.paused} onChange={(e) => setForm({ ...form, paused: e.target.checked })} />
            Pause new alerts (ideas already open are still followed)</label>
          <label className="flex items-center gap-3 text-sm"><input type="checkbox" className="h-4 w-4" disabled={ro || !form.telegram_available} checked={form.notify_telegram} onChange={(e) => setForm({ ...form, notify_telegram: e.target.checked })} />
            Also send alerts to Telegram {!form.telegram_available && <span className="muted">(not set up on the server)</span>}</label>
          {form.notify_telegram && <label className="grid gap-1 text-sm">Telegram chat ID
            <input className="input !w-56" value={form.telegram_chat_id} disabled={ro} onChange={(e) => setForm({ ...form, telegram_chat_id: e.target.value })} />
            <span className="muted">Message your bot once, then open api.telegram.org/bot&lt;token&gt;/getUpdates to find it.</span></label>}
        </section>
        <div>
          <button className="btn" disabled={ro || save.isPending} onClick={() => save.mutate(form)}>{save.isPending ? "Saving…" : "Save changes"}</button>
          {save.isSuccess && <span className="muted ml-3">Saved.</span>}
          {ro && <span className="muted ml-3">Guests can't change settings.</span>}
          <ErrorNote error={save.error} />
        </div>
      </div>
    </>
  );
}
