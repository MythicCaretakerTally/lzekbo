// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
export type AssetClass = "stock" | "etf" | "crypto";

export interface Quote {
  symbol: string;
  name: string;
  assetClass: AssetClass;
  price: number;
  prevClose: number;
  change: number;
  changePct: number;
  dayHigh: number;
  dayLow: number;
  volume: number;
  bid: number;
  ask: number;
  updatedAt: number;
  spark: number[];
}

export interface Candle {
  t: number;
  o: number;
  h: number;
  l: number;
  c: number;
  v: number;
}

export interface Portfolio {
  cash: number;
  equity: number;
  marketValue: number;
  buyingPower: number;
  dayChange: number;
  dayChangePct: number;
  totalReturn: number;
  totalReturnPct: number;
  startingCash: number;
}

export interface Position {
  symbol: string;
  name: string;
  quantity: number;
  avgCost: number;
  price: number;
  marketValue: number;
  unrealizedPnl: number;
  unrealizedPnlPct: number;
  dayChangePct: number;
}

export interface Order {
  id: string;
  symbol: string;
  side: "buy" | "sell";
  type: "market" | "limit";
  quantity: number;
  status: "open" | "filled" | "cancelled" | "rejected";
  createdAt: number;
  source: "agent" | "manual";
  limitPrice?: number;
  notional?: number;
  fillPrice?: number;
  filledAt?: number;
  reason?: string;
}

export interface Fill {
  id: string;
  orderId: string;
  symbol: string;
  side: "buy" | "sell";
  quantity: number;
  price: number;
  at: number;
  source: string;
  realizedPnl?: number;
}

export interface Activity {
  id: string;
  tool: string;
  args: unknown;
  resultPreview: string;
  ok: boolean;
  ms: number;
  at: number;
}

export interface ToolStep {
  id: string;
  tool: string;
  args: Record<string, unknown>;
  result: string;
  ok: boolean;
  ms: number;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  at: number;
  status: "streaming" | "done" | "error";
  steps: ToolStep[];
  tier?: string;
  model?: string;
  usage?: Record<string, number>;
}

export interface ServerStatus {
  name: string;
  version: string;
  liveMode: boolean;
  agent: { kind: string; model: string; router: string };
  mcp: { http: string; stdio: string };
  tools: number;
  universe: number;
}
