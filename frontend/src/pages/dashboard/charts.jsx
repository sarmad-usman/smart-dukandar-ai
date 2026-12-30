import { useMemo } from "react";

const H = 240, PAD = { l: 48, r: 12, t: 12, b: 28 };
const compact = (n) => (Math.abs(n) >= 1000 ? `${Math.round(n / 100) / 10}k` : `${Math.round(n)}`);

function scale(min, max, a, b) { const span = max - min || 1; return (v) => a + ((v - min) / span) * (b - a); }

/** Line + shaded band (forecast). points: [{label, value, lower, upper}] */
export function BandChart({ w: W = 640, points, label, color = "var(--chart-1)", format = compact }) {
  const g = useMemo(() => {
    const lo = Math.min(...points.map((p) => p.lower ?? p.value));
    const hi = Math.max(...points.map((p) => p.upper ?? p.value));
    const pad = (hi - lo) * 0.1 || 1;
    const x = scale(0, Math.max(points.length - 1, 1), PAD.l, W - PAD.r);
    const y = scale(lo - pad, hi + pad, H - PAD.b, PAD.t);
    const line = points.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p.value)}`).join(" ");
    const band = points.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p.upper ?? p.value)}`).join(" ") + " " +
      [...points].reverse().map((p, i) => `L${x(points.length - 1 - i)},${y(p.lower ?? p.value)}`).join(" ") + " Z";
    const ticks = [0, 1, 2, 3].map((i) => { const v = lo - pad + ((hi - lo + 2 * pad) * i) / 3; return { v, y: y(v) }; });
    return { x, y, line, band, ticks };
  }, [points, W]);
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
      <title>{label}</title>
      {g.ticks.map((t, i) => <g key={i}><line x1={PAD.l} x2={W - PAD.r} y1={t.y} y2={t.y} stroke="var(--chart-grid)" /><text x={PAD.l - 8} y={t.y + 4} textAnchor="end" className="ct">{format(t.v)}</text></g>)}
      <path d={g.band} fill={color} opacity=".16" className="band" />
      <path d={g.line} fill="none" stroke={color} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" pathLength="1" className="draw" />
      {points.map((p, i) => (
        <g key={i}>
          <circle cx={g.x(i)} cy={g.y(p.value)} r="4.5" fill="var(--surface)" stroke={color} strokeWidth="2.5" className="dot"><title>{`${p.label}: ${format(p.value)}`}</title></circle>
          <text x={g.x(i)} y={H - 8} textAnchor="middle" className="ct">{p.label}</text>
        </g>
      ))}
    </svg>
  );
}

/** Grouped bars; series: [{key,color,name}], rows: [{label, ...key: number}] */
export function BarChart({ w: W = 640, rows, series, label, format = compact }) {
  const g = useMemo(() => {
    const all = rows.flatMap((r) => series.map((s) => r[s.key] || 0));
    const lo = Math.min(0, ...all), hi = Math.max(1, ...all);
    const y = scale(lo, hi, H - PAD.b, PAD.t);
    const slot = (W - PAD.l - PAD.r) / rows.length;
    return { y, slot, zero: y(0), ticks: [lo, (lo + hi) / 2, hi].map((v) => ({ v, y: y(v) })) };
  }, [rows, series, W]);
  const bw = Math.min(26, (g.slot - 10) / series.length);
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
      <title>{label}</title>
      {g.ticks.map((t, i) => <g key={i}><line x1={PAD.l} x2={W - PAD.r} y1={t.y} y2={t.y} stroke="var(--chart-grid)" /><text x={PAD.l - 8} y={t.y + 4} textAnchor="end" className="ct">{format(t.v)}</text></g>)}
      {rows.map((r, i) => (
        <g key={i} transform={`translate(${PAD.l + g.slot * i + (g.slot - bw * series.length) / 2},0)`}>
          {series.map((s, j) => {
            const v = r[s.key] || 0, yy = g.y(v);
            return <rect key={s.key} x={j * bw} width={bw - 3} y={Math.min(yy, g.zero)} height={Math.max(2, Math.abs(g.zero - yy))} rx="4" fill={s.color} className="bar" style={{ animationDelay: `${i * 50}ms` }}><title>{`${r.label} ${s.name}: ${format(v)}`}</title></rect>;
          })}
          <text x={(bw * series.length) / 2} y={H - 8} textAnchor="middle" className="ct">{rows.length > 5 && i > 0 ? String(r.label).split(" ")[0] : r.label}</text>
        </g>
      ))}
    </svg>
  );
}

/** Donut; parts: [{key,label,value,color}] */
export function Donut({ parts, label, center }) {
  const total = parts.reduce((s, p) => s + p.value, 0) || 1;
  const R = 52, C = 2 * Math.PI * R;
  let acc = 0;
  return (
    <svg className="donut" viewBox="0 0 140 140" role="img" aria-label={label}>
      <title>{label}</title>
      <circle cx="70" cy="70" r={R} fill="none" stroke="var(--surface-2)" strokeWidth="18" />
      {parts.filter((p) => p.value > 0).map((p) => {
        const len = (p.value / total) * C;
        const el = <circle key={p.key} cx="70" cy="70" r={R} fill="none" stroke={p.color} strokeWidth="18" strokeDasharray={`${Math.max(len - 2, 0)} ${C}`} strokeDashoffset={-acc} transform="rotate(-90 70 70)" className="seg"><title>{`${p.label}: ${p.value}`}</title></circle>;
        acc += len;
        return el;
      })}
      <text x="70" y="76" textAnchor="middle" className="dc">{center ?? total}</text>
    </svg>
  );
}

/** Thin horizontal meter 0..1 */
export function Meter({ value, tone = "var(--chart-1)", label }) {
  return <div className="m-track" role="progressbar" aria-label={label} aria-valuenow={Math.round(value * 100)} aria-valuemin={0} aria-valuemax={100}><i style={{ width: `${Math.min(100, Math.max(0, value * 100))}%`, background: tone }} /></div>;
}
