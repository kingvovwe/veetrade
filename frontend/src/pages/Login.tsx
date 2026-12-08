import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { ErrorNote } from "../components/ui";

export default function Login() {
  const { login, register, guest } = useAuth();
  const { data: st } = useQuery({ queryKey: ["auth-status"], queryFn: () => api<{ registration_open: boolean; slots_used: number; slots_total: number }>("/api/auth/status"), retry: 3 });
  const [mode, setMode] = useState<"login" | "register">("login");
  const [u, setU] = useState(""); const [p, setP] = useState(""); const [code, setCode] = useState("");
  const [err, setErr] = useState<unknown>(null); const [busy, setBusy] = useState(false);

  async function run(fn: () => Promise<void>) {
    setBusy(true); setErr(null);
    try { await fn(); } catch (e) { setErr(e); } finally { setBusy(false); }
  }
  const submit = (e: FormEvent) => { e.preventDefault(); run(() => (mode === "login" ? login(u, p) : register(u, p, code))); };

  return (
    <div className="min-h-screen grid md:grid-cols-[1.1fr_1fr]">
      <section className="bg-ink text-white p-8 md:p-14 flex flex-col justify-between">
        <p className="text-lg font-semibold tracking-tight">Signal Desk</p>
        <div className="my-12 max-w-md">
          <h1 className="text-4xl md:text-5xl font-semibold leading-[1.05] tracking-tight">A clear buy or sell idea, where to get out, and how likely it is to work.</h1>
          <p className="mt-5 text-[#b9c6e4]">Every idea is checked against what really happened, so you can see whether the percentages can be trusted.</p>
        </div>
        <p className="text-sm text-[#9fb0d3]">Ideas only. It never places trades. Not financial advice.</p>
      </section>
      <section className="p-8 md:p-14 flex items-center">
        <form onSubmit={submit} className="w-full max-w-sm mx-auto grid gap-3">
          <h2 className="text-xl font-semibold">{mode === "login" ? "Sign in" : "Create your account"}</h2>
          <label className="grid gap-1 text-sm">Username
            <input className="input" value={u} onChange={(e) => setU(e.target.value)} autoComplete="username" required minLength={3} />
          </label>
          <label className="grid gap-1 text-sm">Password
            <input className="input" type="password" value={p} onChange={(e) => setP(e.target.value)} autoComplete={mode === "login" ? "current-password" : "new-password"} required minLength={mode === "register" ? 10 : 1} />
            {mode === "register" && <span className="muted">At least 10 characters.</span>}
          </label>
          {mode === "register" && (
            <label className="grid gap-1 text-sm">Registration code
              <input className="input" value={code} onChange={(e) => setCode(e.target.value)} required />
            </label>
          )}
          <ErrorNote error={err} />
          <button className="btn mt-1" disabled={busy}>{busy ? "One moment…" : mode === "login" ? "Sign in" : "Create account"}</button>
          <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => run(guest)}>Look around as guest</button>
          {st?.registration_open && (
            <button type="button" className="text-sm underline text-left mt-2" onClick={() => setMode(mode === "login" ? "register" : "login")}>
              {mode === "login" ? `Create an account (${st.slots_total - st.slots_used} of ${st.slots_total} spots left)` : "I already have an account"}
            </button>
          )}
        </form>
      </section>
    </div>
  );
}
