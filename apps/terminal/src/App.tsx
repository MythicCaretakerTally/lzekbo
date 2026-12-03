// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
import { useEffect, useMemo, useState } from "react";
import { useLiveState } from "./store";
import { Chart } from "./components/Chart";
import { ChatPanel } from "./components/ChatPanel";
import { compact, pct, qty, usd } from "./format";
import type { Candle, Fill, Quote } from "./types";

type RailFilter = "all" | "stock" | "etf" | "crypto";
type BottomTab = "positions" | "orders" | "fills" | "mcp";

export default function App() {
  const { state, sendChat, placeOrder, cancelOrder } = useLiveState();
  const [symbol, setSymbol] = useState("HOOD");
  const [filter, setFilter] = useState<RailFilter>("all");
  const [tab, setTab] = useState<BottomTab>("positions");
  const [candles, setCandles] = useState<Candle[]>([]);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [toast, setToast] = useState<Fill | null>(null);

  const quotes = Object.values(state.quotes);
  const active = state.quotes[symbol];

  useEffect(() => {
    fetch(`/api/history?symbol=${symbol}&interval=1h&bars=120`)
      .then((r) => r.json())
      .then(setCandles)
      .catch(() => setCandles([]));
  }, [symbol]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      }
      if (e.key === "Escape") setCmdOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (state.lastFill) {
      setToast(state.lastFill);
      const t = setTimeout(() => setToast(null), 3200);
      return () => clearTimeout(t);
    }
  }, [state.lastFill]);

  const rail = useMemo(
    () => quotes.filter((q) => filter === "all" || q.assetClass === filter).sort((a, b) => b.changePct - a.changePct),
    [quotes, filter],
  );

  const pf = state.portfolio;
  const up = active ? active.changePct >= 0 : true;

  return (
    <div className="app">
      <header className="header">
        <span className="brand">
          <img className="mark" src={`${import.meta.env.BASE_URL}brand-mark.png`} alt="" />
          Remy <small>Trading Terminal</small>
        </span>
        {pf && (
          <div className="header-stats">
            <Stat k="Equity" v={usd(pf.equity)} />
            <Stat k="Day" v={`${usd(pf.dayChange)} · ${pct(pf.dayChangePct)}`} cls={pf.dayChange >= 0 ? "pos" : "neg"} />
            <Stat k="Buying power" v={usd(pf.buyingPower)} />
            <Stat k="All-time" v={pct(pf.totalReturnPct)} cls={pf.totalReturn >= 0 ? "pos" : "neg"} />
          </div>
        )}
        <div className="header-right">
          <button className="badge" onClick={() => setCmdOpen(true)}>
            Search ⌘K
          </button>
          {state.status && (
            <span className="badge">
              {state.status.tools} MCP tools
            </span>
          )}
          <span className={`badge ${state.connected ? "" : "off"}`}>
            <span className="led" /> {state.status?.liveMode ? "live+paper" : "paper"}
          </span>
        </div>
      </header>

      <div className="body">
        <aside className="rail">
          <div className="rail-head">
            {(["all", "stock", "etf", "crypto"] as RailFilter[]).map((f) => (
              <button key={f} className={`chip ${filter === f ? "active" : ""}`} onClick={() => setFilter(f)}>
                {f}
              </button>
            ))}
          </div>
          <div className="rail-list">
            {rail.map((q) => (
              <RailRow key={q.symbol} q={q} active={q.symbol === symbol} onClick={() => setSymbol(q.symbol)} />
            ))}
          </div>
        </aside>

        <main className="center">
          {active && (
            <>
              <div className="chart-head">
                <div>
                  <div className="big">{active.symbol}</div>
                  <div className="sub">{active.name}</div>
                </div>
                <div style={{ marginLeft: 8 }}>
                  <div className="price">{usd(active.price)}</div>
                  <div className={`chg ${up ? "pos" : "neg"}`}>
                    {usd(active.change)} · {pct(active.changePct)}
                  </div>
                </div>
              </div>
              <Chart candles={candles} live={active.price} up={up} />
              <div className="metrics">
                <Metric k="Bid" v={usd(active.bid)} />
                <Metric k="Ask" v={usd(active.ask)} />
                <Metric k="Day high" v={usd(active.dayHigh)} />
                <Metric k="Day low" v={usd(active.dayLow)} />
                <Metric k="Volume" v={compact(active.volume)} />
                <Metric k="Class" v={active.assetClass} />
              </div>

              <Ticket quote={active} onSubmit={placeOrder} />

              <div className="tabs">
                <div className="tabs-head">
                  <TabBtn id="positions" tab={tab} set={setTab} count={state.positions.length} label="Positions" />
                  <TabBtn id="orders" tab={tab} set={setTab} count={state.orders.filter((o) => o.status === "open").length} label="Orders" />
                  <TabBtn id="fills" tab={tab} set={setTab} count={state.fills.length} label="Fills" />
                  <TabBtn id="mcp" tab={tab} set={setTab} count={state.activity.length} label="MCP Log" />
                </div>
                <div className="tabs-body">
                  {tab === "positions" && <PositionsTable rows={state.positions} onPick={setSymbol} />}
                  {tab === "orders" && <OrdersTable rows={state.orders} onCancel={cancelOrder} />}
                  {tab === "fills" && <FillsTable rows={state.fills} />}
                  {tab === "mcp" && <McpLog rows={state.activity} />}
                </div>
              </div>
            </>
          )}
        </main>

        <ChatPanel messages={state.chat} status={state.status} onSend={sendChat} onPick={setSymbol} />
      </div>

      {cmdOpen && (
        <CommandK
          quotes={quotes}
          onPick={(s) => {
            setSymbol(s);
            setCmdOpen(false);
          }}
          onClose={() => setCmdOpen(false)}
        />
      )}
      {toast && (
        <div className="toast">
          <strong className={toast.side === "buy" ? "pos" : "neg"}>{toast.side.toUpperCase()}</strong>{" "}
          {qty(toast.quantity)} <strong>{toast.symbol}</strong> filled @ {usd(toast.price)}
        </div>
      )}
    </div>
  );
}

const Stat = ({ k, v, cls }: { k: string; v: string; cls?: string }) => (
  <div className="stat">
    <span className="k">{k}</span>
    <span className={`v ${cls || ""}`}>{v}</span>
  </div>
);

const Metric = ({ k, v }: { k: string; v: string }) => (
  <div className="metric">
    <div className="k">{k}</div>
    <div className="v">{v}</div>
  </div>
);

function RailRow({ q, active, onClick }: { q: Quote; active: boolean; onClick: () => void }) {
  const up = q.changePct >= 0;
  return (
    <div className={`rail-row ${active ? "active" : ""}`} onClick={onClick}>
      <div>
        <div className="sym">{q.symbol}</div>
        <div className="nm">{q.name}</div>
      </div>
      <div className="px">{usd(q.price)}</div>
      <div className={`pct ${up ? "pos" : "neg"}`}>{pct(q.changePct)}</div>
    </div>
  );
}

function Ticket({ quote, onSubmit }: { quote: Quote; onSubmit: (b: Record<string, unknown>) => Promise<unknown> }) {
  const [side, setSide] = useState<"buy" | "sell">("buy");
  const [type, setType] = useState<"market" | "limit">("market");
  const [mode, setMode] = useState<"notional" | "quantity">("notional");
  const [amount, setAmount] = useState("1000");
  const [limitPrice, setLimitPrice] = useState("");

  const est =
    mode === "notional"
      ? `≈ ${qty(Number(amount) / quote.price || 0)} ${quote.symbol}`
      : `≈ ${usd(Number(amount) * quote.price || 0)}`;

  const submit = () => {
    const body: Record<string, unknown> = { symbol: quote.symbol, side, type };
    if (mode === "notional") body.notional = Number(amount);
    else body.quantity = Number(amount);
    if (type === "limit") body.limitPrice = Number(limitPrice || quote.price);
    onSubmit(body);
  };

  return (
    <div className="ticket">
      <div className="seg">
        <button className={`buy ${side === "buy" ? "active" : ""}`} onClick={() => setSide("buy")}>
          Buy
        </button>
        <button className={`sell ${side === "sell" ? "active" : ""}`} onClick={() => setSide("sell")}>
          Sell
        </button>
      </div>
      <select value={type} onChange={(e) => setType(e.target.value as "market" | "limit")}>
        <option value="market">Market</option>
        <option value="limit">Limit</option>
      </select>
      <select value={mode} onChange={(e) => setMode(e.target.value as "notional" | "quantity")}>
        <option value="notional">Dollars</option>
        <option value="quantity">Shares</option>
      </select>
      <input value={amount} onChange={(e) => setAmount(e.target.value)} placeholder={mode === "notional" ? "$" : "qty"} />
      {type === "limit" && (
        <input value={limitPrice} onChange={(e) => setLimitPrice(e.target.value)} placeholder={`limit ${usd(quote.price)}`} />
      )}
      <span className="est">{est}</span>
      <button className={`submit ${side}`} onClick={submit}>
        {side === "buy" ? "Buy" : "Sell"} {quote.symbol}
      </button>
    </div>
  );
}

const TabBtn = ({ id, tab, set, count, label }: { id: BottomTab; tab: BottomTab; set: (t: BottomTab) => void; count: number; label: string }) => (
  <button className={`tab ${tab === id ? "active" : ""}`} onClick={() => set(id)}>
    {label}
    <span className="count">{count}</span>
  </button>
);

function PositionsTable({ rows, onPick }: { rows: import("./types").Position[]; onPick: (s: string) => void }) {
  if (!rows.length) return <div className="empty">No open positions. Try “Buy $1,000 of the top gainer”.</div>;
  return (
    <table>
      <thead>
        <tr>
          <th>Symbol</th>
          <th>Qty</th>
          <th>Avg cost</th>
          <th>Price</th>
          <th>Value</th>
          <th>Unrealized</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((p) => (
          <tr key={p.symbol} onClick={() => onPick(p.symbol)} style={{ cursor: "pointer" }}>
            <td style={{ fontFamily: "var(--sans)", fontWeight: 600 }}>{p.symbol}</td>
            <td>{qty(p.quantity)}</td>
            <td>{usd(p.avgCost)}</td>
            <td>{usd(p.price)}</td>
            <td>{usd(p.marketValue)}</td>
            <td className={p.unrealizedPnl >= 0 ? "pos" : "neg"}>
              {usd(p.unrealizedPnl)} · {pct(p.unrealizedPnlPct)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function OrdersTable({ rows, onCancel }: { rows: import("./types").Order[]; onCancel: (id: string) => void }) {
  if (!rows.length) return <div className="empty">No orders yet.</div>;
  return (
    <table>
      <thead>
        <tr>
          <th>Symbol</th>
          <th>Side</th>
          <th>Type</th>
          <th>Qty</th>
          <th>Price</th>
          <th>Status</th>
          <th>Src</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        {rows.map((o) => (
          <tr key={o.id}>
            <td style={{ fontFamily: "var(--sans)", fontWeight: 600 }}>{o.symbol}</td>
            <td className={o.side === "buy" ? "pos" : "neg"}>{o.side}</td>
            <td>{o.type}</td>
            <td>{qty(o.quantity)}</td>
            <td>{o.fillPrice ? usd(o.fillPrice) : o.limitPrice ? usd(o.limitPrice) : "—"}</td>
            <td>
              <span className={`pill ${o.status}`}>{o.status}</span>
            </td>
            <td style={{ color: "var(--text-faint)" }}>{o.source}</td>
            <td>{o.status === "open" && <button className="link" onClick={() => onCancel(o.id)}>cancel</button>}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function FillsTable({ rows }: { rows: Fill[] }) {
  if (!rows.length) return <div className="empty">No executions yet.</div>;
  return (
    <table>
      <thead>
        <tr>
          <th>Symbol</th>
          <th>Side</th>
          <th>Qty</th>
          <th>Price</th>
          <th>Realized</th>
          <th>Time</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((f) => (
          <tr key={f.id}>
            <td style={{ fontFamily: "var(--sans)", fontWeight: 600 }}>{f.symbol}</td>
            <td className={f.side === "buy" ? "pos" : "neg"}>{f.side}</td>
            <td>{qty(f.quantity)}</td>
            <td>{usd(f.price)}</td>
            <td className={(f.realizedPnl ?? 0) >= 0 ? "pos" : "neg"}>
              {f.realizedPnl != null ? usd(f.realizedPnl) : "—"}
            </td>
            <td style={{ color: "var(--text-faint)" }}>{new Date(f.at).toLocaleTimeString()}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function McpLog({ rows }: { rows: import("./types").Activity[] }) {
  if (!rows.length) return <div className="empty">No MCP tool calls yet. Ask the agent to trade.</div>;
  return (
    <table>
      <thead>
        <tr>
          <th>Tool</th>
          <th>Result</th>
          <th>ms</th>
          <th>Time</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((a) => (
          <tr key={a.id}>
            <td style={{ color: a.ok ? "var(--green)" : "var(--red)" }}>{a.tool}</td>
            <td style={{ textAlign: "left", color: "var(--text-dim)", maxWidth: 380, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              {a.resultPreview}
            </td>
            <td>{a.ms}</td>
            <td style={{ color: "var(--text-faint)" }}>{new Date(a.at).toLocaleTimeString()}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function CommandK({ quotes, onPick, onClose }: { quotes: Quote[]; onPick: (s: string) => void; onClose: () => void }) {
  const [q, setQ] = useState("");
  const [idx, setIdx] = useState(0);
  const results = quotes
    .filter((x) => x.symbol.toLowerCase().includes(q.toLowerCase()) || x.name.toLowerCase().includes(q.toLowerCase()))
    .slice(0, 8);
  return (
    <div className="cmdk-backdrop" onClick={onClose}>
      <div className="cmdk" onClick={(e) => e.stopPropagation()}>
        <input
          autoFocus
          value={q}
          placeholder="Search symbols…"
          onChange={(e) => {
            setQ(e.target.value);
            setIdx(0);
          }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") setIdx((i) => Math.min(i + 1, results.length - 1));
            if (e.key === "ArrowUp") setIdx((i) => Math.max(i - 1, 0));
            if (e.key === "Enter" && results[idx]) onPick(results[idx].symbol);
          }}
        />
        <div className="cmdk-list">
          {results.map((r, i) => (
            <div key={r.symbol} className={`cmdk-row ${i === idx ? "active" : ""}`} onClick={() => onPick(r.symbol)}>
              <span>
                <strong>{r.symbol}</strong> <span style={{ color: "var(--text-dim)" }}>{r.name}</span>
              </span>
              <span className="num">{usd(r.price)}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
