import { useState } from "react";
import { Button, Card, ErrorState, PageHeader, Skeleton, useToast } from "../../ui";
import { useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { api } from "../../lib/api";
import { Bars, PLAN_KEYS, Share, num } from "./common";

export default function Insights() {
  const t = useT();
  const toast = useToast();
  const d = useApi("/admin/insights?days=30");
  const [busy, setBusy] = useState(false);
  async function pdf() {
    setBusy(true);
    try { await api.download("/admin/report.pdf", "platform-report.pdf"); } catch (e) { toast.error(e.message); } finally { setBusy(false); }
  }
  const x = d.data;
  const series = (k) => (x ? x.series.map((s) => ({ label: s.day, value: s[k] })) : []);
  return (
    <div className="page">
      <PageHeader title={t("adm.ins.title")} subtitle={t("adm.ins.sub")} actions={<Button icon="download" loading={busy} onClick={pdf}>{t("adm.ins.download")}</Button>} />
      {d.error && !x ? <ErrorState error={d.error} onRetry={d.reload} /> : !x ? <Skeleton h={220} /> : <>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(170px,1fr))", gap: 12 }}>
          {[["adm.ov.shops", x.totals.shops], ["adm.ov.waiting", x.totals.waiting], ["adm.ins.verified", x.totals.verified], ["adm.ov.ai", x.totals.ai_calls_month], ["adm.ins.tokens", num(x.totals.ai_tokens_month)],
            ["adm.ov.errors", x.totals.ai_errors_month], ["adm.ins.avgMs", x.totals.avg_ai_ms == null ? "-" : `${num(x.totals.avg_ai_ms)} ms`]].map(([k, v]) => (
            <div key={k} className="card" style={{ padding: 16 }}><div className="muted" style={{ fontSize: 13 }}>{t(k)}</div><div style={{ fontSize: 26, fontWeight: 700 }} dir="ltr">{typeof v === "number" ? num(v) : v}</div></div>))}
        </div>
        <div className="grid cols-2">
          <Card title={t("adm.ins.signups")}><Bars data={series("signups")} label={t("adm.ins.signups")} /></Card>
          <Card title={t("adm.ins.activeShops")}><Bars data={series("active_shops")} label={t("adm.ins.activeShops")} color="var(--chart-2)" /></Card>
          <Card title={t("adm.ins.aiCalls")}><Bars data={series("ai_calls")} label={t("adm.ins.aiCalls")} color="var(--chart-3)" /></Card>
          <Card title={t("adm.ins.status")}><Share rows={Object.entries(x.status).map(([k, v]) => ({ label: t(`st.${k}`), value: v }))} /></Card>
          <Card title={t("adm.plans.perPlan")}><Share rows={PLAN_KEYS.map((k) => ({ label: t(`plan.name.${k}`), value: x.plans[k] || 0 }))} /></Card>
        </div>
        <p className="muted" style={{ fontSize: 13 }}>{t("adm.privacy")}</p>
      </>}
    </div>
  );
}
