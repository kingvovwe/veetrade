import AddIcon from "@mui/icons-material/Add";
import CloseIcon from "@mui/icons-material/Close";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { AppSettings } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNote, PageTitle } from "../components/ui";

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
  const add = () => { const s = sym.trim().toUpperCase(); if (s && !form.symbols.includes(s)) setForm({ ...form, symbols: [...form.symbols, s] }); setSym(""); };

  return (
    <>
      <PageTitle>Settings</PageTitle>
      <div className="grid gap-5 max-w-2xl">
        <section className="card p-5">
          <h2 className="font-semibold">Markets to watch</h2>
          <p className="muted">Binance spot pairs, like BTCUSDT. Changing this affects both of you.</p>
          <div className="flex flex-wrap gap-2 mt-3">
            {form.symbols.map((s) => (
              <span key={s} className="inline-flex items-center gap-1 bg-paper border border-line rounded-full pl-3 pr-1 h-8 text-sm">{s}
                <button disabled={ro || form.symbols.length === 1} aria-label={`Remove ${s}`} className="h-6 w-6 grid place-items-center rounded-full hover:bg-line disabled:opacity-40"
                  onClick={() => setForm({ ...form, symbols: form.symbols.filter((x) => x !== s) })}><CloseIcon sx={{ fontSize: 14 }} /></button>
              </span>
            ))}
          </div>
          {!ro && <div className="flex gap-2 mt-3">
            <input className="input !w-48" value={sym} placeholder="ETHUSDT" onChange={(e) => setSym(e.target.value.replace(/[^a-zA-Z0-9]/g, ""))} onKeyDown={(e) => e.key === "Enter" && add()} aria-label="Add a market" />
            <button className="btn btn-ghost" onClick={add}><AddIcon fontSize="small" /> Add</button>
          </div>}
        </section>
        <section className="card p-5 grid gap-3">
          <label className="flex items-center gap-3 text-sm"><input type="checkbox" className="h-4 w-4" disabled={ro} checked={form.paused} onChange={(e) => setForm({ ...form, paused: e.target.checked })} />
            Pause scanning (no new signals; open ones keep being tracked)</label>
          <label className="flex items-center gap-3 text-sm"><input type="checkbox" className="h-4 w-4" disabled={ro || !form.telegram_available} checked={form.notify_telegram} onChange={(e) => setForm({ ...form, notify_telegram: e.target.checked })} />
            Also send alerts to Telegram {!form.telegram_available && <span className="muted">(no bot token on the server)</span>}</label>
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
