import { useState } from "react";
import { Badge, Button, Card, EmptyState, ErrorState, Field, Input, PageHeader, Sheet, Skeleton, useToast } from "../../ui";
import { useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { api } from "../../lib/api";
import { when } from "./common";

export default function Registrations() {
  const t = useT();
  const toast = useToast();
  const list = useApi("/admin/shops?status=pending");
  const [busy, setBusy] = useState("");
  const [rej, setRej] = useState(null);
  const [reason, setReason] = useState("");

  async function approve(s) {
    setBusy(`a${s.id}`);
    try { await api.post(`/admin/shops/${s.id}/approve`); toast.show(t("adm.reg.approved")); list.reload(); } catch (e) { toast.error(e.message); } finally { setBusy(""); }
  }
  async function reject() {
    setBusy(`r${rej.id}`);
    try { await api.post(`/admin/shops/${rej.id}/reject`, { reason: reason.trim() }); toast.show(t("adm.reg.rejected")); setRej(null); setReason(""); list.reload(); } catch (e) { toast.error(e.message); } finally { setBusy(""); }
  }
  return (
    <div className="page">
      <PageHeader title={t("adm.reg.title")} subtitle={t("adm.reg.sub")} />
      {list.error && !list.data ? <ErrorState error={list.error} onRetry={list.reload} /> : !list.data ? <Skeleton h={140} />
        : list.data.length === 0 ? <EmptyState icon="user" title={t("adm.reg.none")} />
        : <div className="stack">{list.data.map((s) => (
          <Card key={s.id}>
            <div className="row between" style={{ gap: 12, flexWrap: "wrap", alignItems: "flex-start" }}>
              <div style={{ minWidth: 0 }}>
                <h3 style={{ margin: 0 }}>{s.name}</h3>
                <div className="muted" style={{ fontSize: 14, marginTop: 4, overflowWrap: "anywhere" }}>
                  {t("adm.reg.owner")}: <b>{s.owner}</b> · {t("adm.reg.city")}: {s.city || "-"}<br />
                  {t("adm.reg.phone")}: <span dir="ltr">{s.contact}</span> · {t("adm.reg.email")}: <span dir="ltr">{s.email || "-"}</span><br />
                  {t("adm.reg.applied")}: <span dir="ltr">{when(s.created_at)}</span>
                </div>
                <div style={{ marginTop: 8 }}><Badge tone={s.email_verified ? "ok" : "warn"}>{s.email_verified ? t("adm.reg.mailOk") : t("adm.reg.mailNo")}</Badge></div>
              </div>
              <div className="row" style={{ gap: 8 }}>
                <Button icon="check" loading={busy === `a${s.id}`} onClick={() => approve(s)}>{t("adm.reg.approve")}</Button>
                <Button variant="danger" disabled={!!busy} onClick={() => { setReason(""); setRej(s); }}>{t("adm.reg.reject")}</Button>
              </div>
            </div>
          </Card>))}</div>}
      <Sheet open={!!rej} onClose={() => setRej(null)} title={t("adm.reg.rejectTitle")}>
        <div className="stack">
          <p className="muted">{t("adm.reg.rejectHelp")}</p>
          <Field label={t("adm.reg.reason")}>{(p) => <Input {...p} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={200} />}</Field>
          <Button variant="danger" loading={!!rej && busy === `r${rej.id}`} onClick={reject}>{t("adm.reg.reject")}</Button>
        </div>
      </Sheet>
    </div>
  );
}
