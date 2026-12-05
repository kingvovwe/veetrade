import type { ReactNode } from "react";

export function Stat({ label, value, sub }: { label: string; value: ReactNode; sub?: string }) {
  return (
    <div className="card p-4">
      <p className="muted">{label}</p>
      <p className="text-2xl font-semibold mt-1">{value}</p>
      {sub && <p className="muted mt-0.5">{sub}</p>}
    </div>
  );
}
export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="card p-8 text-center">
      <p className="font-medium">{title}</p>
      {children && <div className="muted mt-1 max-w-md mx-auto">{children}</div>}
    </div>
  );
}
export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  return <p role="alert" className="text-sm text-short mt-2">{error instanceof Error ? error.message : "Something went wrong"}</p>;
}
export function PageTitle({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return <div className="flex items-center justify-between gap-3 mb-5"><h1 className="text-2xl font-semibold tracking-tight">{children}</h1>{action}</div>;
}
