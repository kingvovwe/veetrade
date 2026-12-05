import NotificationsNoneIcon from "@mui/icons-material/NotificationsNone";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { Notifications } from "../api/types";
import { ago } from "../lib";

export default function NotificationBell() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["notifications"], queryFn: () => api<Notifications>("/api/notifications"), refetchInterval: 30_000 });
  const readAll = useMutation({
    mutationFn: () => api("/api/notifications/read-all", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });

  useEffect(() => {
    const h = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);

  return (
    <div className="relative" ref={ref}>
      <button className="btn btn-ghost !px-2.5 relative" aria-label="Notifications" aria-expanded={open}
        onClick={() => { setOpen((o) => !o); if (!open && data?.unread) readAll.mutate(); }}>
        <NotificationsNoneIcon fontSize="small" />
        {!!data?.unread && <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-short text-white text-[11px] grid place-items-center">{data.unread}</span>}
      </button>
      {open && (
        <div className="absolute right-0 mt-2 w-[min(92vw,360px)] card shadow-lg z-30 max-h-[70vh] overflow-auto">
          {data?.items.length ? data.items.map((n) => (
            <div key={n.id} className={`px-4 py-3 border-b border-line last:border-0 ${n.unread ? "bg-[#f3f8f8]" : ""}`}>
              <p className="text-sm font-medium">{n.title}</p>
              <p className="muted">{n.body}</p>
              <p className="text-xs text-[#8a96ad] mt-1">{ago(n.created_at)}</p>
            </div>
          )) : <p className="p-4 muted">No alerts yet. New signals and finished training runs show up here.</p>}
        </div>
      )}
    </div>
  );
}
