import { Badge } from "../../ui";
import { useT } from "../../i18n";

export const PLAN_KEYS = ["starter", "standard", "pro", "business"];
export const when = (v) => (v ? String(v).replace("T", " ").slice(0, 16) : "");
export const num = (v) => Number(v || 0).toLocaleString("en");

const TONE = { pending: "warn", active: "ok", suspended: "warn", blocked: "danger", deleting: "danger" };
export function StatusBadge({ status }) {
  const t = useT();
  return <Badge tone={TONE[status] || ""}>{t(`st.${status}`)}</Badge>;
}

/** Small bar chart drawn with plain SVG. data: [{label, value}] */
export function Bars({ data, label, color = "var(--chart-1)", height = 120 }) {
  const w = 600, pad = 4;
  const max = Math.max(1, ...data.map((d) => d.value));
  const bw = (w - pad * 2) / Math.max(1, data.length);
  return (
    <svg viewBox={`0 0 ${w} ${height + 18}`} role="img" aria-label={label} style={{ width: "100%", height: "auto", display: "block" }}>
      <title>{label}</title>
      <line x1="0" x2={w} y1={height} y2={height} stroke="var(--chart-grid)" />
      {data.map((d, i) => {
        const h = Math.round((d.value / max) * (height - 8));
        return <rect key={i} x={pad + i * bw + 1} y={height - h} width={Math.max(2, bw - 3)} height={h} rx="2" fill={color} opacity={d.value ? 1 : 0.25}><title>{`${d.label}: ${num(d.value)}`}</title></rect>;
      })}
      <text x="0" y={height + 14} className="ct" fontSize="11" fill="var(--muted)">{data[0]?.label?.slice(5)}</text>
      <text x={w} y={height + 14} textAnchor="end" className="ct" fontSize="11" fill="var(--muted)">{data[data.length - 1]?.label?.slice(5)}</text>
    </svg>
  );
}

/** Horizontal share bars: rows [{label, value, tone}] */
export function Share({ rows }) {
  const total = Math.max(1, rows.reduce((s, r) => s + r.value, 0));
  return (
    <div className="stack" style={{ gap: 10 }}>
      {rows.map((r) => (
        <div key={r.label}>
          <div className="row between" style={{ fontSize: 14 }}><span>{r.label}</span><b dir="ltr">{num(r.value)}</b></div>
          <div style={{ height: 8, borderRadius: 6, background: "var(--chart-grid)", overflow: "hidden" }}><div style={{ width: `${(r.value / total) * 100}%`, height: "100%", background: r.color || "var(--chart-1)" }} /></div>
        </div>
      ))}
    </div>
  );
}
