import { Badge, Button, Card, ErrorState, Skeleton, useToast } from "../../ui";
import { useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { api } from "../../lib/api";

export function SystemStatus() {
  const t = useT();
  const s = useApi("/admin/system");
  const rows = s.data ? [
    ["db", s.data.database, true], ["secret", s.data.secret_set, s.data.secret_set], ["groq", s.data.groq_key, s.data.groq_key],
    ["gemini", s.data.gemini_key, s.data.gemini_key], ["mail", s.data.mail, s.data.mail], ["appUrl", s.data.app_url, s.data.app_url],
    ["models", s.data.models_trained, s.data.models_trained > 0], ["tz", s.data.timezone, true],
  ] : [];
  return (
    <Card title={t("sys.title")}>
      {s.error && !s.data ? <ErrorState error={s.error} onRetry={s.reload} /> : !s.data ? <Skeleton h={90} />
        : <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(220px,1fr))", gap: 8 }}>
          {rows.map(([k, v, ok]) => <div key={k} className="row between" style={{ padding: "6px 0" }}><span>{t(`sys.${k}`)}</span>
            <Badge tone={ok ? "ok" : "warn"}>{typeof v === "boolean" ? (v ? t("sys.yes") : t("sys.no")) : String(v)}</Badge></div>)}
        </div>}
      <p className="muted" style={{ fontSize: 12, marginBottom: 0 }}>{t("sys.note")}</p>
    </Card>
  );
}

export function FeedbackList() {
  const t = useT();
  const toast = useToast();
  const f = useApi("/admin/feedback");
  async function mark(x) { try { await api.patch(`/admin/feedback/${x.id}`, { resolved: !x.resolved }); f.reload(); } catch (e) { toast.error(e.message); } }
  return (
    <Card title={t("fb.title")}>
      {f.error && !f.data ? <ErrorState error={f.error} onRetry={f.reload} /> : !f.data ? <Skeleton h={80} />
        : f.data.length === 0 ? <div className="muted">{t("fb.none")}</div>
        : <div className="stack" style={{ gap: 0 }}>{f.data.map((x) => (
          <div key={x.id} className="row between" style={{ padding: "10px 0", borderBottom: "1px solid var(--border)", gap: 12, alignItems: "flex-start", opacity: x.resolved ? 0.55 : 1 }}>
            <div style={{ minWidth: 0 }}>
              <div className="row" style={{ gap: 8, flexWrap: "wrap" }}><Badge tone={x.kind === "problem" ? "danger" : x.kind === "idea" ? "info" : ""}>{t(`help.${x.kind}`)}</Badge><b>{x.shop}</b><span className="muted" dir="ltr">{x.phone}</span></div>
              <div style={{ marginTop: 4, overflowWrap: "anywhere" }}>{x.message}</div>
              <div className="muted" style={{ fontSize: 12 }} dir="ltr">{String(x.created_at).replace("T", " ").slice(0, 16)}</div>
            </div>
            <Button size="sm" variant="secondary" onClick={() => mark(x)}>{x.resolved ? t("fb.reopen") : t("fb.done")}</Button>
          </div>))}</div>}
    </Card>
  );
}
