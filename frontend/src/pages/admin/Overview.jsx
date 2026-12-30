import { Link } from "react-router-dom";
import { Badge, Button, Card, ErrorState, PageHeader, Skeleton } from "../../ui";
import { useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { num } from "./common";

export default function Overview() {
  const t = useT();
  const o = useApi("/admin/overview");
  const d = o.data;
  const tiles = d ? [
    ["waiting", d.waiting, "warn"], ["shops", d.shops], ["active", d.active_7d], ["signups7", d.signups_7d], ["suspended", d.suspended],
    ["ai", d.ai_calls_month], ["errors", d.ai_errors_month, d.ai_errors_month ? "danger" : ""], ["feedback", d.open_feedback], ["planReq", d.pending_plans],
  ] : [];
  const need = d ? [[d.waiting, "/admin/registrations", "adm.nav.registrations"], [d.pending_plans, "/admin/plans", "adm.nav.plans"], [d.open_feedback, "/admin/feedback", "adm.nav.feedback"]].filter((x) => x[0] > 0) : [];
  return (
    <div className="page">
      <PageHeader title={t("adm.ov.title")} subtitle={t("adm.ov.sub")} />
      {o.error && !d ? <ErrorState error={o.error} onRetry={o.reload} /> : !d ? <Skeleton h={160} /> : <>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(170px,1fr))", gap: 12 }}>
          {tiles.map(([k, v, tone]) => (
            <div key={k} className="card" style={{ padding: 16 }}>
              <div className="muted" style={{ fontSize: 13 }}>{t(`adm.ov.${k}`)}</div>
              <div style={{ fontSize: 28, fontWeight: 700 }} dir="ltr">{num(v)}{tone && v > 0 ? <> <Badge tone={tone}>!</Badge></> : null}</div>
            </div>))}
        </div>
        <Card title={t("adm.ov.attention")}>
          {need.length === 0 ? <div className="muted">{t("adm.ov.nothing")}</div> : <div className="stack" style={{ gap: 10 }}>{need.map(([n, to, key]) => (
            <div key={to} className="row between"><span><b>{n}</b> · {t(key)}</span><Link to={to}><Button size="sm" variant="secondary">{t(key)}</Button></Link></div>))}</div>}
        </Card>
        <p className="muted" style={{ fontSize: 13 }}>{t("adm.privacy")}</p>
      </>}
    </div>
  );
}
