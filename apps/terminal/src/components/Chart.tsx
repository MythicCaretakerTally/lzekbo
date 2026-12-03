// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
import { useEffect, useMemo, useRef, useState } from "react";
import type { Candle } from "../types";
import { usd } from "../format";

type Mode = "area" | "candles";

export function Chart({ candles, live, up }: { candles: Candle[]; live: number; up: boolean }) {
  const [mode, setMode] = useState<Mode>("area");
  const wrapRef = useRef<HTMLDivElement>(null);
  const [dims, setDims] = useState({ w: 800, h: 340 });
  const [hover, setHover] = useState<{ x: number; c: Candle } | null>(null);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setDims({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const { w, h } = dims;
  const pad = { t: 14, r: 8, b: 18, l: 8 };
  const data = candles.length ? candles : [];
  const color = up ? "var(--green)" : "var(--red)";

  const { min, max } = useMemo(() => {
    if (!data.length) return { min: 0, max: 1 };
    let lo = Infinity;
    let hi = -Infinity;
    for (const c of data) {
      lo = Math.min(lo, mode === "candles" ? c.l : c.c);
      hi = Math.max(hi, mode === "candles" ? c.h : c.c);
    }
    const padding = (hi - lo) * 0.08 || hi * 0.02;
    return { min: lo - padding, max: hi + padding };
  }, [data, mode]);

  const x = (i: number) => pad.l + (i / Math.max(data.length - 1, 1)) * (w - pad.l - pad.r);
  const y = (v: number) => pad.t + (1 - (v - min) / (max - min || 1)) * (h - pad.t - pad.b);

  const linePath = data.map((c, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(c.c).toFixed(1)}`).join(" ");
  const areaPath = `${linePath} L${x(data.length - 1).toFixed(1)},${h - pad.b} L${x(0).toFixed(1)},${h - pad.b} Z`;

  const onMove = (e: React.MouseEvent) => {
    if (!data.length) return;
    const rect = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
    const px = e.clientX - rect.left;
    const i = Math.round(((px - pad.l) / (w - pad.l - pad.r)) * (data.length - 1));
    const c = data[Math.max(0, Math.min(data.length - 1, i))];
    if (c) setHover({ x: px, c });
  };

  return (
    <div className="chart-block">
      <div className="modes">
        {(["area", "candles"] as Mode[]).map((m) => (
          <button key={m} className={`chip ${mode === m ? "active" : ""}`} onClick={() => setMode(m)}>
            {m}
          </button>
        ))}
      </div>
      <div className="chart-wrap" ref={wrapRef}>
        <svg viewBox={`0 0 ${w} ${h}`} onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
          <defs>
            <linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={color} stopOpacity="0.28" />
              <stop offset="100%" stopColor={color} stopOpacity="0" />
            </linearGradient>
          </defs>
          {mode === "area" && data.length > 0 && (
            <>
              <path d={areaPath} fill="url(#fill)" />
              <path d={linePath} fill="none" stroke={color} strokeWidth="1.8" />
            </>
          )}
          {mode === "candles" &&
            data.map((c, i) => {
              const cx = x(i);
              const bw = Math.max(1.5, (w - pad.l - pad.r) / data.length - 1.5);
              const green = c.c >= c.o;
              const col = green ? "var(--green)" : "var(--red)";
              const yo = y(c.o);
              const yc = y(c.c);
              return (
                <g key={i}>
                  <line x1={cx} x2={cx} y1={y(c.h)} y2={y(c.l)} stroke={col} strokeWidth="1" opacity="0.8" />
                  <rect
                    x={cx - bw / 2}
                    y={Math.min(yo, yc)}
                    width={bw}
                    height={Math.max(1, Math.abs(yc - yo))}
                    fill={col}
                  />
                </g>
              );
            })}
          {hover && (
            <line x1={hover.x} x2={hover.x} y1={pad.t} y2={h - pad.b} stroke="var(--border-2)" strokeDasharray="3 3" />
          )}
          <line x1={pad.l} x2={w - pad.r} y1={y(live)} y2={y(live)} stroke={color} strokeDasharray="2 4" opacity="0.5" />
        </svg>
        {hover && (
          <div
            className="chart-tip"
            style={{ left: Math.min(hover.x + 12, w - 130), top: pad.t + 4 }}
          >
            O {usd(hover.c.o)} · H {usd(hover.c.h)}
            <br />L {usd(hover.c.l)} · C {usd(hover.c.c)}
          </div>
        )}
      </div>
    </div>
  );
}
