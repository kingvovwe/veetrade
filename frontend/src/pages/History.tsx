import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api/client";
import type { Signal } from "../api/types";
import SignalRow from "../components/SignalRow";
import { Empty, PageTitle } from "../components/ui";

const FILTERS = [["", "All"], ["open", "Still open"], ["tp_hit", "Won"], ["sl_hit", "Lost"], ["expired", "Timed out"]] as const;

export default function History() {
  const [status, setStatus] = useState("");
  const [symbol, setSymbol] = useState("");
  const [page, setPage] = useState(0);
  const size = 20;
  const q = useQuery({ queryKey: ["signals", "history", status, symbol, page], placeholderData: (p) => p,
    queryFn: () => api<Signal[]>(`/api/signals?limit=${size}&offset=${page * size}${status ? `&status=${status}` : ""}${symbol ? `&symbol=${symbol}` : ""}`) });
  return (
    <>
      <PageTitle>Past ideas</PageTitle>
      <div className="flex flex-wrap gap-2 mb-4">
        {FILTERS.map(([v, l]) => (
          <button key={v} onClick={() => { setStatus(v); setPage(0); }} aria-pressed={status === v}
            className={`btn btn-ghost !h-9 ${status === v ? "!bg-ink !text-white" : ""}`}>{l}</button>
        ))}
        <input className="input !w-40 !h-9" placeholder="Market, e.g. BTCUSDT" value={symbol}
          onChange={(e) => { setSymbol(e.target.value.toUpperCase().replace(/[^A-Z0-9/]/g, "")); setPage(0); }} aria-label="Filter by market" />
      </div>
      <div className="grid gap-3">
        {q.data?.length ? q.data.map((s) => <SignalRow key={s.id} s={s} />) : <Empty title="Nothing here yet">Ideas appear once a turned-on AI model finds a setup.</Empty>}
      </div>
      <div className="flex gap-2 mt-5">
        <button className="btn btn-ghost" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>Newer</button>
        <button className="btn btn-ghost" disabled={(q.data?.length ?? 0) < size} onClick={() => setPage((p) => p + 1)}>Older</button>
      </div>
    </>
  );
}
