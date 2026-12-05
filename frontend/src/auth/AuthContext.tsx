import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, getStoredSession, storeSession } from "../api/client";
import type { Session, User } from "../api/types";

interface Ctx {
  user: User | null;
  login: (u: string, p: string) => Promise<void>;
  register: (u: string, p: string, code: string) => Promise<void>;
  guest: () => Promise<void>;
  logout: () => void;
}
const AuthCtx = createContext<Ctx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(() => getStoredSession<Session>()?.user ?? null);

  const accept = useCallback((s: Session) => { storeSession(s); setUser(s.user); }, []);
  const logout = useCallback(() => { storeSession(null); setUser(null); }, []);

  useEffect(() => {
    const h = () => setUser(null);
    window.addEventListener("signaldesk:logout", h);
    return () => window.removeEventListener("signaldesk:logout", h);
  }, []);

  const value = useMemo<Ctx>(() => ({
    user,
    login: async (username, password) => accept(await api<Session>("/api/auth/login", { method: "POST", json: { username, password } })),
    register: async (username, password, code) => accept(await api<Session>("/api/auth/register", { method: "POST", json: { username, password, code } })),
    guest: async () => accept(await api<Session>("/api/auth/guest", { method: "POST" })),
    logout,
  }), [user, accept, logout]);

  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export function useAuth(): Ctx {
  const c = useContext(AuthCtx);
  if (!c) throw new Error("useAuth outside provider");
  return c;
}
