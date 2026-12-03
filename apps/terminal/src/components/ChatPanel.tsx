// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import { useEffect, useRef, useState } from "react";
import type { ChatMessage, ServerStatus } from "../types";
import { md } from "../format";

const SUGGESTS = [
  "Buy $1,000 of the top gainer",
  "What are today's movers?",
  "Analyze NVDA",
  "Show my portfolio",
  "Sell everything",
];

export function ChatPanel({
  messages,
  status,
  onSend,
  onPick,
}: {
  messages: ChatMessage[];
  status: ServerStatus | null;
  onSend: (m: string) => void;
  onPick: (symbol: string) => void;
}) {
  const [text, setText] = useState("");
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const submit = () => {
    const t = text.trim();
    if (!t) return;
    onSend(t);
    setText("");
  };

  const agentLabel = status?.agent.kind === "builtin" ? "rules engine" : status?.agent.model;

  return (
    <div className="chat">
      <div className="chat-head">
        <span className="brand" style={{ fontSize: 11 }}>
          <img className="ava" src={`${import.meta.env.BASE_URL}agent-avatar.png`} alt="" />
          Agent
        </span>
        <span className="model">
          {agentLabel} · {status?.agent.router}
        </span>
      </div>

      <div className="messages">
        {messages.length === 0 && (
          <div className="msg assistant">
            <div className="bubble">
              <p>
                <strong>Remy agent online.</strong> I execute every request through real MCP tool
                calls against your paper account. Ask me to trade, analyze, or manage the book.
              </p>
            </div>
          </div>
        )}
        {messages.map((m) => (
          <div key={m.id} className={`msg ${m.role}`}>
            {m.steps?.length > 0 && (
              <div className="steps">
                {m.steps.map((s) => (
                  <div key={s.id} className={`step ${s.ok ? "" : "err"}`}>
                    <span className="tk">{s.tool}</span>
                    <span>{s.ok ? "✓" : "✗"}</span>
                  </div>
                ))}
              </div>
            )}
            {(m.content || m.status === "streaming") && (
              <div className="bubble">
                {m.content ? (
                  <span dangerouslySetInnerHTML={{ __html: md(m.content) }} onClick={(e) => tickerClick(e, onPick)} />
                ) : (
                  <span className="typing">
                    <span />
                    <span />
                    <span />
                  </span>
                )}
              </div>
            )}
            {m.role === "assistant" && m.tier && (
              <span className="model" style={{ fontSize: 9 }}>
                tier {m.tier}
              </span>
            )}
          </div>
        ))}
        <div ref={endRef} />
      </div>

      {messages.length === 0 && (
        <div className="suggests">
          {SUGGESTS.map((s) => (
            <button key={s} className="suggest" onClick={() => onSend(s)}>
              {s}
            </button>
          ))}
        </div>
      )}

      <div className="composer">
        <input
          value={text}
          placeholder="Ask Remy to trade…"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()}
        />
        <button onClick={submit}>Send</button>
      </div>
    </div>
  );
}

function tickerClick(e: React.MouseEvent, onPick: (s: string) => void) {
  const t = e.target as HTMLElement;
  if (t.tagName === "STRONG") {
    const m = t.textContent?.match(/^[A-Z]{1,6}$/);
    if (m) onPick(m[0]);
  }
}
