import { Badge, Card, Skeleton } from "../../ui";
import { useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { num } from "../../lib/format";

/** The real numbers for this month, read from the server's own usage log. */
export default function UsageCard() {
  const t = useT();
  const { data: u, error } = useApi("/usage");
  if (error && !u) return null;
  if (!u) return <Card title={t("usage.title")}><Skeleton h={120} /></Card>;
  const limit = u.voice_limit;
  const pct = limit ? Math.min(100, (u.voice_used / limit) * 100) : 0;
  const max = Math.max(1, ...u.by_day.map((d) => d.n));
  return (
    <Card title={t("usage.title")} action={<Badge>{u.month}</Badge>}>
      <div className="row between" style={{ marginBottom: 8, alignItems: "baseline" }}>
        <span><b style={{ fontSize: 28 }}>{num(u.voice_used)}</b><span className="muted"> {limit ? t("usage.ofLimit", { n: num(limit) }) : t("usage.unlimited")}</span></span>
        <span className="muted" style={{ fontSize: 13 }}>{t("usage.resets", { d: u.resets_on })}</span>
      </div>
      <div className="meter" role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100} aria-label={t("usage.voiceEntries")}><i style={{ width: limit ? `${pct}%` : "100%" }} /></div>
      <div className="usage-grid">
        <div><small>{t("usage.calls")}</small><b>{num(u.calls)}</b></div>
        <div><small>{t("usage.tokens")}</small><b>{num(u.tokens_total)}</b><em>{t("usage.inOut", { i: num(u.tokens_in), o: num(u.tokens_out) })}</em></div>
        <div><small>{t("usage.speed")}</small><b>{u.avg_ms ? `${num(u.avg_ms)} ms` : "-"}</b></div>
        <div><small>{t("usage.failed")}</small><b>{num(u.errors)}</b><em>{t("usage.failedNote")}</em></div>
      </div>
      {u.by_day.length > 0 && (
        <div className="usage-days" aria-label={t("usage.byDay")}>
          {u.by_day.map((d) => <span key={d.day} title={`${d.day}: ${d.n}`}><i style={{ height: `${Math.max(8, (d.n / max) * 100)}%` }} /><small>{d.day.slice(8)}</small></span>)}
        </div>
      )}
      {u.recent.length > 0 && (
        <table className="usage-table">
          <thead><tr><th>{t("usage.when")}</th><th>{t("usage.kind")}</th><th>{t("usage.tokens")}</th><th>{t("usage.speed")}</th></tr></thead>
          <tbody>{u.recent.map((r, i) => (
            <tr key={i}><td>{r.created_at.replace("T", " ").slice(5, 16)}</td><td>{r.kind === "voice" ? t("usage.voice") : t("usage.typed")}{!r.counted && <small className="muted"> · {t("usage.notCounted")}</small>}</td>
              <td>{num(r.tokens_in + r.tokens_out)}</td><td>{r.latency_ms} ms</td></tr>
          ))}</tbody>
        </table>
      )}
    </Card>
  );
}
