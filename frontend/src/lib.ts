export const fmtPrice = (n: number) =>
  n >= 1000 ? n.toLocaleString(undefined, { maximumFractionDigits: 2 }) : n >= 1 ? n.toFixed(4) : n.toPrecision(5);
export const pct = (n: number | null | undefined, d = 0) => (n == null ? "-" : `${(n * 100).toFixed(d)}%`);
export const rfmt = (n: number | null | undefined) => (n == null ? "-" : `${n >= 0 ? "+" : ""}${n.toFixed(2)}R`);
export function ago(iso: string): string {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 90) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}
export const STATUS_LABEL: Record<string, string> = { open: "Open", tp_hit: "Target hit", sl_hit: "Stopped out", expired: "Expired" };
