// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
import { useEffect, useMemo, useRef, useState } from "react";

type Page = "overview" | "sessions" | "router" | "approvals" | "settings";

interface ToolStep {
  id: string;
  tool: string;
  ok: boolean;
}
interface Msg {
  id: string;
  role: "user" | "assistant";
  content: string;
  status: string;
  steps: ToolStep[];
  tier?: string;
  model?: string;
  usage?: Record<string, number>;
}
interface Session {
  id: string;
  title: string;
  created_at: number;
  updated_at: number;
  prompt_tokens: number;
  completion_tokens: number;
}
interface Status {
  version: string;
  liveMode: boolean;
  agent: { kind: string; model: string; router: string };
  mcp: { http: string; stdio: string };
  tools: number;
  universe: number;
}
interface Approval {
  id: string;
  tool: string;
  args: Record<string, unknown>;
  reason: string;
  status: string;
}
interface RouterTurn {
  session: string;
  tier: string;
  model: string;
  prompt: number;
  completion: number;
  at: number;
}

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
function md(src: string): string {
  const out: string[] = [];
  let inList = false;
  for (const raw of esc(src).split("\n")) {
    const line = raw.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/`([^`]+)`/g, "<code>$1</code>");
    if (/^\s*[-*]\s+/.test(line)) {
      if (!inList) (out.push("<ul>"), (inList = true));
      out.push(`<li>${line.replace(/^\s*[-*]\s+/, "")}</li>`);
    } else {
      if (inList) (out.push("</ul>"), (inList = false));
      if (line.trim()) out.push(`<p>${line}</p>`);
    }
  }
  if (inList) out.push("</ul>");
  return out.join("");
}

async function j<T>(url: string, init?: RequestInit): Promise<T> {
  return (await fetch(url, init)).json();
}

export default function App() {
  const [page, setPage] = useState<Page>("overview");
  const [status, setStatus] = useState<Status | null>(null);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [active, setActive] = useState<string | null>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [routerLog, setRouterLog] = useState<RouterTurn[]>([]);
  const wsRef = useRef<WebSocket | null>(null);

  const refreshSessions = () => j<Session[]>("/api/sessions").then(setSessions);

  useEffect(() => {
    j<Status>("/api/status").then(setStatus);
    refreshSessions();
    j<Approval[]>("/api/approvals").then(setApprovals);

    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws`);
    wsRef.current = ws;
    ws.onmessage = (ev) => {
      const { type, data } = JSON.parse(ev.data);
      if (type === "chat") {
        const msg = data as Msg;
        setMessages((cur) => {
          const idx = cur.findIndex((m) => m.id === msg.id);
          if (idx >= 0) {
            const next = [...cur];
            next[idx] = msg;
            return next;
          }
          return [...cur, msg];
        });
        if (msg.role === "assistant" && msg.status === "done" && msg.tier) {
          setRouterLog((l) =>
            [{ session: active || "", tier: msg.tier!, model: msg.model || "", prompt: msg.usage?.prompt || 0, completion: msg.usage?.completion || 0, at: Date.now() }, ...l].slice(0, 50),
          );
        }
      }
      if (type === "approval") {
        setApprovals((a) => {
          const d = data as Approval;
          const rest = a.filter((x) => x.id !== d.id);
          return d.status === "pending" ? [d, ...rest] : rest;
        });
      }
    };
    return () => ws.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const openSession = async (id: string) => {
    setActive(id);
    setPage("sessions");
    setMessages(await j<Msg[]>(`/api/sessions/${id}`));
  };

  const newSession = () => {
    setActive(null);
    setMessages([]);
    setPage("sessions");
  };

  const send = async (text: string) => {
    const res = await j<{ sessionId: string }>("/api/chat", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ message: text, sessionId: active }),
    });
    if (!active) {
      setActive(res.sessionId);
      setTimeout(refreshSessions, 400);
    }
  };

  const resolve = (id: string, approved: boolean) =>
    fetch(`/api/approvals/${id}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ approved }),
    });

  const totalCost = useMemo(
    () => sessions.reduce((a, s) => a + s.prompt_tokens + s.completion_tokens, 0),
    [sessions],
  );

  return (
    <div className="shell">
      <aside className="side">
        <div className="brand">
          <img className="mark" src={`${import.meta.env.BASE_URL}brand-mark.png`} alt="" />
          Remy
        </div>
        {(
          [
            ["overview", "Overview"],
            ["sessions", "Sessions"],
            ["router", "Router"],
            ["approvals", "Approvals"],
            ["settings", "Settings"],
          ] as [Page, string][]
        ).map(([id, label]) => (
          <button key={id} className={`nav ${page === id ? "active" : ""}`} onClick={() => setPage(id)}>
            {label}
            {id === "approvals" && approvals.length > 0 && <span className="badge">{approvals.length}</span>}
            {id === "sessions" && <span className="badge">{sessions.length}</span>}
          </button>
        ))}
        <div className="foot">
          v{status?.version}
          <br />
          {status?.tools} MCP tools
          <br />
          {status?.liveMode ? "live+paper" : "paper only"}
        </div>
      </aside>

      <main className="main">
        {page === "overview" && <Overview status={status} sessions={sessions} totalCost={totalCost} onOpen={openSession} />}
        {page === "sessions" && (
          <Sessions
            sessions={sessions}
            active={active}
            messages={messages}
            onOpen={openSession}
            onNew={newSession}
            onSend={send}
          />
        )}
        {page === "router" && <RouterPage log={routerLog} status={status} />}
        {page === "approvals" && <Approvals approvals={approvals} onResolve={resolve} />}
        {page === "settings" && <Settings status={status} />}
      </main>
    </div>
  );
}

function Overview({ status, sessions, totalCost, onOpen }: { status: Status | null; sessions: Session[]; totalCost: number; onOpen: (id: string) => void }) {
  return (
    <>
      <div className="page-title">Overview</div>
      <div className="page-sub">One gateway, one turn loop — across CLI, control, and the trading terminal.</div>
      <div className="grid cards" style={{ marginBottom: 24 }}>
        <Card k="Provider" v={status?.agent.kind === "builtin" ? "builtin" : status?.agent.model || "—"} />
        <Card k="Router" v={status?.agent.router || "—"} />
        <Card k="Sessions" v={String(sessions.length)} />
        <Card k="Tokens used" v={totalCost.toLocaleString()} />
        <Card k="MCP tools" v={String(status?.tools ?? "—")} />
        <Card k="Universe" v={String(status?.universe ?? "—")} />
      </div>
      <div className="page-title" style={{ fontSize: 15 }}>
        Recent sessions
      </div>
      <table style={{ marginTop: 10 }}>
        <thead>
          <tr>
            <th>Title</th>
            <th>Updated</th>
            <th>Tokens</th>
          </tr>
        </thead>
        <tbody>
          {sessions.slice(0, 8).map((s) => (
            <tr key={s.id} style={{ cursor: "pointer" }} onClick={() => onOpen(s.id)}>
              <td style={{ fontFamily: "var(--sans)" }}>{s.title}</td>
              <td>{new Date(s.updated_at).toLocaleString()}</td>
              <td>{s.prompt_tokens + s.completion_tokens}</td>
            </tr>
          ))}
          {!sessions.length && (
            <tr>
              <td colSpan={3} className="empty">
                No sessions yet. Start one under Sessions.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </>
  );
}

function Sessions({ sessions, active, messages, onOpen, onNew, onSend }: { sessions: Session[]; active: string | null; messages: Msg[]; onOpen: (id: string) => void; onNew: () => void; onSend: (t: string) => void }) {
  const [text, setText] = useState("");
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => endRef.current?.scrollIntoView({ behavior: "smooth" }), [messages]);
  const submit = () => {
    if (!text.trim()) return;
    onSend(text.trim());
    setText("");
  };
  return (
    <>
      <div style={{ display: "flex", alignItems: "center", marginBottom: 14 }}>
        <div>
          <div className="page-title">Sessions</div>
          <div className="page-sub" style={{ margin: 0 }}>
            Full agent transcripts with inline tool calls.
          </div>
        </div>
        <button className="btn green" style={{ marginLeft: "auto" }} onClick={onNew}>
          New session
        </button>
      </div>
      <div className="sessions">
        <div className="session-list">
          {sessions.map((s) => (
            <div key={s.id} className={`session-item ${s.id === active ? "active" : ""}`} onClick={() => onOpen(s.id)}>
              <div className="t">{s.title}</div>
              <div className="m">
                {new Date(s.updated_at).toLocaleTimeString()} · {s.prompt_tokens + s.completion_tokens} tok
              </div>
            </div>
          ))}
          {!sessions.length && <div className="empty">No sessions</div>}
        </div>
        <div className="thread">
          <div className="thread-msgs">
            {!messages.length && <div className="empty">Send a message to start the session.</div>}
            {messages.map((m) => (
              <div key={m.id} className={`msg ${m.role}`}>
                {m.steps?.length > 0 && (
                  <div className="chips">
                    {m.steps.map((s) => (
                      <span key={s.id} className={`chip-tool ${s.ok ? "" : "err"}`}>
                        {s.tool} {s.ok ? "✓" : "✗"}
                      </span>
                    ))}
                  </div>
                )}
                {m.content && <div className="bubble" dangerouslySetInnerHTML={{ __html: md(m.content) }} />}
                {m.role === "assistant" && m.tier && (
                  <span className="m" style={{ fontSize: 10, color: "var(--text-faint)", fontFamily: "var(--mono)" }}>
                    <span className={`tier ${m.tier}`}>{m.tier}</span> {m.model}
                  </span>
                )}
              </div>
            ))}
            <div ref={endRef} />
          </div>
          <div className="composer">
            <input
              value={text}
              placeholder="Message the agent…"
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && submit()}
            />
            <button className="btn green" onClick={submit}>
              Send
            </button>
          </div>
        </div>
      </div>
    </>
  );
}

function RouterPage({ log, status }: { log: RouterTurn[]; status: Status | null }) {
  return (
    <>
      <div className="page-title">Router</div>
      <div className="page-sub">
        Strategy <code className="inline">{status?.agent.router}</code>. Each turn is scored into a tier so the
        cheapest capable model runs it.
      </div>
      <div className="grid cards" style={{ marginBottom: 22 }}>
        <Card k="R0 · Trivial" v="greetings" />
        <Card k="R1 · Simple" v="one quote/order" />
        <Card k="R2 · Hard" v="analysis" />
        <Card k="R3 · Critical" v="live / liquidate" />
      </div>
      <table>
        <thead>
          <tr>
            <th>Tier</th>
            <th>Model</th>
            <th>Prompt</th>
            <th>Completion</th>
            <th>Time</th>
          </tr>
        </thead>
        <tbody>
          {log.map((t, i) => (
            <tr key={i}>
              <td>
                <span className={`tier ${t.tier}`}>{t.tier}</span>
              </td>
              <td>{t.model}</td>
              <td>{t.prompt}</td>
              <td>{t.completion}</td>
              <td>{new Date(t.at).toLocaleTimeString()}</td>
            </tr>
          ))}
          {!log.length && (
            <tr>
              <td colSpan={5} className="empty">
                Route decisions appear here as you chat.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </>
  );
}

function Approvals({ approvals, onResolve }: { approvals: Approval[]; onResolve: (id: string, ok: boolean) => void }) {
  return (
    <>
      <div className="page-title">Approvals</div>
      <div className="page-sub">Large paper orders and all live-crypto actions pause here until you decide.</div>
      <div className="grid" style={{ gap: 12 }}>
        {approvals.map((a) => (
          <div key={a.id} className="approval">
            <div>
              <div className="tool">{a.tool}</div>
              <div style={{ color: "var(--text-dim)", marginTop: 4 }}>{a.reason}</div>
              <div className="num" style={{ fontSize: 11, color: "var(--text-faint)", marginTop: 4 }}>
                {JSON.stringify(a.args)}
              </div>
            </div>
            <div className="acts">
              <button className="btn green sm" onClick={() => onResolve(a.id, true)}>
                Approve
              </button>
              <button className="btn red sm" onClick={() => onResolve(a.id, false)}>
                Deny
              </button>
            </div>
          </div>
        ))}
        {!approvals.length && <div className="empty">No pending approvals.</div>}
      </div>
    </>
  );
}

function Settings({ status }: { status: Status | null }) {
  return (
    <>
      <div className="page-title">Settings</div>
      <div className="page-sub">Runtime configuration lives in ~/.remy/config.toml (edit via `remy onboard`).</div>
      <Row k="Provider" v={status?.agent.kind === "builtin" ? "builtin (no key)" : status?.agent.model || "—"} />
      <Row k="Router strategy" v={status?.agent.router || "—"} />
      <Row k="Mode" v={status?.liveMode ? "live crypto + paper" : "paper only"} />
      <Row k="MCP (HTTP)" v={status?.mcp.http || "—"} />
      <Row k="MCP (stdio)" v={status?.mcp.stdio || "—"} />
      <Row k="Trading terminal" v="/trade/" />
    </>
  );
}

const Card = ({ k, v }: { k: string; v: string }) => (
  <div className="card">
    <div className="k">{k}</div>
    <div className="v">{v}</div>
  </div>
);
const Row = ({ k, v }: { k: string; v: string }) => (
  <div className="settings-row">
    <span className="lbl">{k}</span>
    <span className="val">{v}</span>
  </div>
);
