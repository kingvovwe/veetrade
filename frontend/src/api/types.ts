export interface User { id: number; username: string; is_guest: boolean }
export interface Session { token: string; user: User }
export type Side = "long" | "short";
export type SignalStatus = "open" | "tp_hit" | "sl_hit" | "expired";

export interface Signal {
  id: number; symbol: string; timeframe: string; side: Side;
  entry: number; stop_loss: number; take_profit: number; risk_reward: number;
  probability: number; expected_r: number; confidence: "high" | "medium" | "low";
  regime: string; context: Record<string, number>; status: SignalStatus; horizon: number;
  bar_time: string; generated_at: string; expires_at: string; closed_at: string | null;
  exit_price: number | null; realized_r: number | null; model_version_id: number | null;
}

export interface Agg { n: number; win_rate: number | null; avg_r: number | null; total_r: number }
export interface CalBin { lo: number; hi: number; predicted: number; actual: number; n: number }
export interface Summary {
  open: number; total: number; closed: Agg; equity: { t: string; r: number }[];
  calibration: CalBin[]; by_symbol: Record<string, Agg>; by_side: Record<string, Agg>; by_regime: Record<string, Agg>;
}

export interface SideMetrics {
  auc: number; brier: number; base_rate: number; n_test: number; threshold: number;
  trades_at_threshold: number; win_rate_at_threshold: number | null; ev_r_net: number; ev_se: number;
  enabled: boolean; calibration: CalBin[];
}
export interface ModelVersion {
  id: number; timeframe: string; symbols: string[]; status: "ready" | "rejected"; is_active: boolean;
  created_at: string; training_run_id: number | null;
  metrics: { long: SideMetrics; short: SideMetrics; passed: boolean; rows: { train: number; val: number; test: number };
    test_period: { from: string; to: string }; params?: { tp_atr: number; sl_atr: number; horizon: number } };
}
export interface TrainingRun {
  id: number; status: "queued" | "running" | "completed" | "failed"; symbols: string[]; timeframe: string;
  bars: number; error: string | null; model_version_id: number | null; passed: boolean | null;
  created_at: string; finished_at: string | null;
}
export interface AppSettings {
  symbols: string[]; paused: boolean; notify_telegram: boolean; telegram_chat_id: string; telegram_available: boolean; twelvedata_available: boolean;
}
export interface TrainingConfig { kaggle_configured: boolean; twelvedata_configured: boolean; timeframes: string[] }
export interface NotificationItem { id: number; kind: string; title: string; body: string; created_at: string; unread: boolean }
export interface Notifications { unread: number; items: NotificationItem[] }
