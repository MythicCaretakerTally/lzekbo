import { useEffect, useRef, useState } from "react";
import type {
  Activity,
  ChatMessage,
  Fill,
  Order,
  Portfolio,
  Position,
  Quote,
  ServerStatus,
} from "./types";

export interface LiveState {
  status: ServerStatus | null;
  quotes: Record<string, Quote>;
  portfolio: Portfolio | null;
  positions: Position[];
  orders: Order[];
  fills: Fill[];
  activity: Activity[];
  chat: ChatMessage[];
  sessionId: string | null;
  connected: boolean;
  lastFill: Fill | null;
}

const initial: LiveState = {
  status: null,
  quotes: {},
  portfolio: null,
  positions: [],
  orders: [],
  fills: [],
  activity: [],
  chat: [],
  sessionId: null,
  connected: false,
  lastFill: null,
};

async function json<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  return (await res.json()) as T;
}

export function useLiveState() {
  const [state, setState] = useState<LiveState>(initial);
  const sessionRef = useRef<string | null>(null);

  useEffect(() => {
    let mounted = true;
    const patch = (p: Partial<LiveState>) => mounted && setState((s) => ({ ...s, ...p }));

    (async () => {
      const [status, quotes, portfolio, positions, orders, fills, activity] = await Promise.all([
        json<ServerStatus>("/api/status"),
        json<Quote[]>("/api/quotes"),
        json<Portfolio>("/api/portfolio"),
        json<Position[]>("/api/positions"),
        json<Order[]>("/api/orders"),
        json<Fill[]>("/api/fills"),
        json<Activity[]>("/api/activity"),
      ]);
      const qmap: Record<string, Quote> = {};
      quotes.forEach((q) => (qmap[q.symbol] = q));
      patch({ status, quotes: qmap, portfolio, positions, orders, fills, activity });
    })();

    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws`);
    ws.onopen = () => patch({ connected: true });
    ws.onclose = () => patch({ connected: false });
    ws.onmessage = (ev) => {
      const { type, data } = JSON.parse(ev.data);
      setState((s) => {
        switch (type) {
          case "quotes": {
            const qmap = { ...s.quotes };
            (data as Quote[]).forEach((q) => (qmap[q.symbol] = q));
            return { ...s, quotes: qmap };
          }
          case "portfolio":
            return { ...s, portfolio: data };
          case "positions":
            return { ...s, positions: data };
          case "orders":
            return { ...s, orders: data };
          case "fill":
            return { ...s, lastFill: data, fills: [data, ...s.fills].slice(0, 100) };
          case "activity":
            return { ...s, activity: [data, ...s.activity].slice(0, 200) };
          case "chat": {
            const msg = data as ChatMessage;
            const chat = [...s.chat];
            const idx = chat.findIndex((m) => m.id === msg.id);
            if (idx >= 0) chat[idx] = msg;
            else chat.push(msg);
            return { ...s, chat };
          }
          default:
            return s;
        }
      });
    };

    return () => {
      mounted = false;
      ws.close();
    };
  }, []);

  const sendChat = async (message: string) => {
    const res = await json<{ sessionId: string }>("/api/chat", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ message, sessionId: sessionRef.current }),
    });
    sessionRef.current = res.sessionId;
    setState((s) => ({ ...s, sessionId: res.sessionId }));
  };

  const placeOrder = async (body: Record<string, unknown>) => {
    const res = await fetch("/api/orders", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
    return res.json();
  };

  const cancelOrder = (id: string) => fetch(`/api/orders/${id}/cancel`, { method: "POST" });

  return { state, sendChat, placeOrder, cancelOrder };
}
