// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
export const usd = (v: number, min = 2) =>
  `$${v.toLocaleString("en-US", { minimumFractionDigits: v !== 0 && Math.abs(v) < 1 ? 4 : min, maximumFractionDigits: Math.abs(v) < 1 ? 4 : min })}`;

export const pct = (v: number) => `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`;

export const compact = (v: number) =>
  v >= 1e9 ? `${(v / 1e9).toFixed(1)}B` : v >= 1e6 ? `${(v / 1e6).toFixed(1)}M` : v >= 1e3 ? `${(v / 1e3).toFixed(1)}K` : `${v}`;

export const qty = (v: number) => (Math.abs(v) < 1 ? v.toFixed(6) : v.toFixed(4)).replace(/\.?0+$/, "");

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

/** Minimal, safe markdown → HTML for chat bubbles (bold, code, lists, line breaks). */
export function md(src: string): string {
  const lines = esc(src).split("\n");
  const out: string[] = [];
  let inList = false;
  for (const raw of lines) {
    const line = raw
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
    if (/^\s*[-*]\s+/.test(line)) {
      if (!inList) {
        out.push("<ul>");
        inList = true;
      }
      out.push(`<li>${line.replace(/^\s*[-*]\s+/, "")}</li>`);
    } else {
      if (inList) {
        out.push("</ul>");
        inList = false;
      }
      if (line.trim()) out.push(`<p>${line}</p>`);
    }
  }
  if (inList) out.push("</ul>");
  return out.join("");
}
