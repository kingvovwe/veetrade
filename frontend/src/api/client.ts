const BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") ?? "http://localhost:8000";
const KEY = "signaldesk.session";

export function getStoredSession<T>(): T | null {
  try { return JSON.parse(localStorage.getItem(KEY) ?? "null") as T | null; } catch { return null; }
}
export function storeSession(s: unknown | null) {
  if (s) localStorage.setItem(KEY, JSON.stringify(s)); else localStorage.removeItem(KEY);
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const session = getStoredSession<{ token: string }>();
  const headers = new Headers(init.headers);
  if (session?.token) headers.set("Authorization", `Bearer ${session.token}`);
  let body = init.body;
  if (init.json !== undefined) { headers.set("Content-Type", "application/json"); body = JSON.stringify(init.json); }
  let res: Response;
  try {
    // free hosting sleeps when idle: the first request can take up to a minute
    res = await fetch(BASE + path, { ...init, headers, body });
  } catch {
    throw new ApiError(0, "Can't reach the server. If it was idle, wait a minute for it to wake up and retry.");
  }
  if (res.status === 401 && session) {
    storeSession(null);
    window.dispatchEvent(new Event("signaldesk:logout"));
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const d = await res.json();
      msg = typeof d.detail === "string" ? d.detail : Array.isArray(d.detail) ? d.detail.map((x: { msg: string }) => x.msg).join(", ") : msg;
    } catch { /* ignore */ }
    throw new ApiError(res.status, msg);
  }
  return (await res.json()) as T;
}
