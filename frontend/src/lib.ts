import type { Side } from "./api/types";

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

export const SIDE: Record<Side, string> = { long: "Buy", short: "Sell" };
export const STATUS_LABEL: Record<string, string> = {
  open: "Still open", tp_hit: "Won: take-profit reached", sl_hit: "Lost: stop-loss reached", expired: "Timed out",
};
export const STATUS_SHORT: Record<string, string> = { tp_hit: "Won", sl_hit: "Lost", expired: "Timed out", open: "Open" };
export const REGIME: Record<string, string> = {
  uptrend: "Rising market", downtrend: "Falling market", range: "Sideways market", "high volatility": "Fast, jumpy market",
};
export const TF_LABEL: Record<string, string> = {
  "15m": "15-minute", "30m": "30-minute", "1h": "1-hour", "2h": "2-hour", "4h": "4-hour", "1d": "daily",
};

const NAMES: Record<string, string> = {
  BTCUSDT: "Bitcoin", ETHUSDT: "Ethereum", SOLUSDT: "Solana", BNBUSDT: "BNB", PAXGUSDT: "Gold (token)",
  "XAU/USD": "Gold", "XAG/USD": "Silver", "EUR/USD": "Euro / US dollar", "GBP/USD": "Pound / US dollar", "USD/JPY": "US dollar / Yen",
};
export const marketName = (s: string) => (NAMES[s] ? `${NAMES[s]} (${s})` : s);
export const shortName = (s: string) => NAMES[s]?.split(" (")[0] ?? s;
export const group = (s: string): "crypto" | "markets" => (s.includes("/") ? "markets" : "crypto");
export const GROUP_LABEL = { crypto: "Crypto", markets: "Gold & forex" } as const;

export const SUGGESTIONS: Record<"crypto" | "markets", string[]> = {
  crypto: ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "PAXGUSDT"],
  markets: ["XAU/USD", "XAG/USD", "EUR/USD", "GBP/USD", "USD/JPY"],
};
