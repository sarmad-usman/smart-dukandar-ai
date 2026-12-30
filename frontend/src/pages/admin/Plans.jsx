import { useState } from "react";
import { Badge, Button, Card, EmptyState, ErrorState, PageHeader, Skeleton, useToast } from "../../ui";
import { useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { api } from "../../lib/api";
import { PLAN_KEYS, Share, StatusBadge } from "./common";

export default function Plans() {
  const t = useT();
  const toast = useToast();
  const shops = useApi("/admin/shops");
  const reqs = useApi("/admin/plan-requests");
  const info = useApi("/plans");
  const [pick, setPick] = useState({});
  const [busy, setBusy] = useState("");
  async function apply(s) {
    const plan = pick[s.id];
    if (!plan || plan === s.plan) return;
    setBusy(`p${s.id}`);
    try { await api.post(`/admin/shops/${s.id}/plan`, { plan }); toast.show(t("adm.shop.planSaved")); shops.reload(); reqs.reload(); setPick((p) => ({ ...p, [s.id]: undefined })); } catch (e) { toast.error(e.message); } finally { setBusy(""); }
  }
  async function decide(r, d) {
    setBusy(`r${r.id}`);
    try { await api.post(`/admin/plan-requests/${r.id}/${d}`); toast.show(t(d === "approve" ? "admin.approved" : "admin.rejected")); reqs.reload(); shops.reload(); } catch (e) { toast.error(e.message); } finally { setBusy(""); }
  }
  const list = (shops.data || []).filter((s) => s.status !== "pending");
  const counts = Object.fromEntries(PLAN_KEYS.map((k) => [k, list.filter((s) => s.plan === k).length]));
  const lim = (k) => { const v = info.data?.plans?.[k]?.voice_limit; return v == null ? t("adm.plans.unlimited") : v; };
  return (
    <div className="page">
      <PageHeader title={t("adm.plans.title")} subtitle={t("adm.plans.sub")} />
      <div className="grid cols-2">
        <Card title={t("adm.plans.perPlan")}>{shops.data ? <Share rows={PLAN_KEYS.map((k) => ({ label: `${t(`plan.name.${k}`)} · ${t("adm.plans.voiceLimit")}: ${info.data ? lim(k) : "-"}`, value: counts[k] }))} /> : <Skeleton h={100} />}</Card>
        <Card title={<>{t("admin.planRequests")} {reqs.data?.length ? <Badge tone="warn">{reqs.data.length}</Badge> : null}</>}>
          {reqs.error && !reqs.data ? <ErrorState error={reqs.error} onRetry={reqs.reload} /> : !reqs.data ? <Skeleton h={60} /> : reqs.data.length === 0 ? <div className="muted">{t("admin.noRequests")}</div>
            : <div className="stack" style={{ gap: 10 }}>{reqs.data.map((r) => (
              <div key={r.id} className="row between" style={{ padding: "8px 0", borderBottom: "1px solid var(--border)" }}>
                <div><b>{r.shop_name}</b><div className="muted" style={{ fontSize: 13 }}>{t(`plan.name.${r.current}`)} → <b>{t(`plan.name.${r.requested}`)}</b></div></div>
                <div className="row"><Button size="sm" loading={busy === `r${r.id}`} onClick={() => decide(r, "approve")}>{t("admin.approve")}</Button><Button size="sm" variant="danger" disabled={busy === `r${r.id}`} onClick={() => decide(r, "reject")}>{t("admin.reject")}</Button></div>
              </div>))}</div>}
        </Card>
      </div>
      <Card style={{ padding: 0 }}><h3 style={{ padding: "18px 20px 8px" }}>{t("adm.plans.perShop")}</h3>
        {shops.error && !shops.data ? <ErrorState error={shops.error} onRetry={shops.reload} /> : !shops.data ? <div style={{ padding: 20 }}><Skeleton h={120} /></div>
          : list.length === 0 ? <EmptyState icon="store" title={t("adm.shops.none")} />
          : <div className="scroll-x"><table className="table" style={{ width: "100%" }}>
            <thead><tr><th>{t("admin.shop")}</th><th>{t("adm.shops.status")}</th><th>{t("admin.plan")}</th><th /></tr></thead>
            <tbody>{list.map((s) => (
              <tr key={s.id}><td><b>{s.name}</b><div className="muted" style={{ fontSize: 12 }} dir="ltr">{s.contact}</div></td><td><StatusBadge status={s.status} /></td>
                <td><select className="input" style={{ minWidth: 140 }} aria-label={`${t("admin.plan")}: ${s.name}`} value={pick[s.id] || s.plan} onChange={(e) => setPick({ ...pick, [s.id]: e.target.value })}>{PLAN_KEYS.map((k) => <option key={k} value={k}>{t(`plan.name.${k}`)}</option>)}</select></td>
                <td><Button size="sm" loading={busy === `p${s.id}`} disabled={!pick[s.id] || pick[s.id] === s.plan} onClick={() => apply(s)}>{t("adm.plans.apply")}</Button></td></tr>))}</tbody>
          </table></div>}
      </Card>
    </div>
  );
}
