import { useState } from "react";
import { Badge, Button, Card, EmptyState, ErrorState, Field, Input, PageHeader, PasswordInput, Segmented, Sheet, Skeleton, Toggle, useToast } from "../../ui";
import { useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { api } from "../../lib/api";
import { PLAN_KEYS, StatusBadge, when } from "./common";

function Section({ title, children }) {
  return <div className="stack" style={{ gap: 10, paddingTop: 14, borderTop: "1px solid var(--border)" }}><h4 style={{ margin: 0 }}>{title}</h4>{children}</div>;
}

function Manage({ shop, onClose, onChanged }) {
  const t = useT();
  const toast = useToast();
  const [f, setF] = useState({ name: shop.name, owner: shop.owner, contact: shop.contact, email: shop.email || "", city: shop.city || "", email_verified: !!shop.email_verified });
  const [reason, setReason] = useState("");
  const [plan, setPlan] = useState(shop.plan);
  const [pw, setPw] = useState("");
  const [days, setDays] = useState("7");
  const [busy, setBusy] = useState("");
  const logins = useApi(`/admin/shops/${shop.id}/logins`);
  const deleting = shop.status === "deleting";
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  async function run(key, fn, okMsg, close = false) {
    setBusy(key);
    try { await fn(); if (okMsg) toast.show(t(okMsg)); onChanged(); if (close) onClose(); } catch (e) { toast.error(e.message); } finally { setBusy(""); }
  }
  const setStatus = (status) => {
    if (status === "blocked" && !window.confirm(t("adm.shop.confirmBlock"))) return;
    run("st", () => api.post(`/admin/shops/${shop.id}/status`, { status, reason: reason.trim() }), "adm.shop.statusSaved");
  };
  return (
    <Sheet open onClose={onClose} title={shop.name}>
      <div className="stack" style={{ gap: 14 }}>
        <div className="row" style={{ gap: 8, flexWrap: "wrap" }}><StatusBadge status={shop.status} /><Badge>{t(`plan.name.${shop.plan}`)}</Badge><span className="muted" style={{ fontSize: 13 }} dir="ltr">{t("adm.shops.lastLogin")}: {shop.last_login ? when(shop.last_login) : t("adm.shops.never")}</span></div>
        <p className="muted" style={{ fontSize: 13, margin: 0 }}>{t("adm.privacy")}</p>

        <Section title={t("adm.shop.details")}>
          <Field label={t("adm.shop.name")}>{(p) => <Input {...p} value={f.name} onChange={set("name")} />}</Field>
          <Field label={t("adm.shop.owner")}>{(p) => <Input {...p} value={f.owner} onChange={set("owner")} />}</Field>
          <Field label={t("adm.shop.phone")}>{(p) => <Input {...p} value={f.contact} onChange={set("contact")} inputMode="tel" />}</Field>
          <Field label={t("adm.shop.email")}>{(p) => <Input {...p} value={f.email} onChange={set("email")} inputMode="email" autoCapitalize="none" />}</Field>
          <Field label={t("adm.shop.city")}>{(p) => <Input {...p} value={f.city} onChange={set("city")} />}</Field>
          <label className="row" style={{ gap: 12 }}><Toggle checked={f.email_verified} onChange={(v) => setF({ ...f, email_verified: v })} label={t("adm.shop.mailVerified")} /><span>{t("adm.shop.mailVerified")}</span></label>
          <Button loading={busy === "d"} onClick={() => run("d", () => api.patch(`/admin/shops/${shop.id}`, f), "adm.shop.saved")}>{t("adm.shop.save")}</Button>
        </Section>

        {!deleting && <Section title={t("adm.shop.statusTitle")}>
          <Field label={t("adm.shop.reason")}>{(p) => <Input {...p} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={200} />}</Field>
          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
            <Button variant="secondary" disabled={shop.status === "active" || !!busy} onClick={() => setStatus("active")}>{t("adm.shop.activate")}</Button>
            <Button variant="secondary" disabled={shop.status === "suspended" || !!busy} onClick={() => setStatus("suspended")}>{t("adm.shop.suspend")}</Button>
            <Button variant="danger" disabled={shop.status === "blocked" || !!busy} onClick={() => setStatus("blocked")}>{t("adm.shop.block")}</Button>
          </div>
          <small className="muted">{t("adm.shop.suspendHelp")}</small><small className="muted">{t("adm.shop.blockHelp")}</small>
        </Section>}

        <Section title={t("adm.shop.planTitle")}>
          <div className="row" style={{ gap: 8 }}>
            <select className="input" aria-label={t("adm.shop.planTitle")} value={plan} onChange={(e) => setPlan(e.target.value)}>{PLAN_KEYS.map((k) => <option key={k} value={k}>{t(`plan.name.${k}`)}</option>)}</select>
            <Button loading={busy === "p"} disabled={plan === shop.plan} onClick={() => run("p", () => api.post(`/admin/shops/${shop.id}/plan`, { plan }), "adm.shop.planSaved")}>{t("adm.shop.planSave")}</Button>
          </div>
        </Section>

        <Section title={t("adm.shop.pwTitle")}>
          <Field label={t("adm.shop.pwNew")}>{(p) => <PasswordInput {...p} value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="new-password" />}</Field>
          <Button variant="secondary" loading={busy === "w"} disabled={pw.length < 6} onClick={() => run("w", async () => { await api.post(`/admin/shops/${shop.id}/reset-password`, { password: pw }); setPw(""); }, "adm.shop.pwSaved")}>{t("adm.shop.pwSave")}</Button>
        </Section>

        <Section title={t("adm.shop.logins")}>
          {!logins.data ? <Skeleton h={40} /> : logins.data.length === 0 ? <div className="muted">{t("adm.shop.noLogins")}</div>
            : <div className="stack" style={{ gap: 4 }}>{logins.data.slice(0, 8).map((l, i) => <div key={i} className="row between" style={{ fontSize: 13 }}><span dir="ltr">{when(l.created_at)} · {l.ip}</span><Badge tone={l.ok ? "ok" : "danger"}>{l.ok ? t("adm.shop.loginOk") : t("adm.shop.loginFail")}</Badge></div>)}</div>}
        </Section>

        <Section title={t("adm.shop.deleteTitle")}>
          {!deleting ? <>
            <small className="muted">{t("adm.shop.deleteHelp")}</small>
            <div className="row" style={{ gap: 8 }}>
              <Field label={t("adm.shop.days")}>{(p) => <Input {...p} inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value.replace(/\D/g, ""))} style={{ maxWidth: 100 }} />}</Field>
              <Button variant="danger" style={{ alignSelf: "flex-end" }} loading={busy === "x"} disabled={!(Number(days) >= 1)} onClick={() => run("x", () => api.post(`/admin/shops/${shop.id}/delete`, { days: Number(days) }), "adm.shop.deleteStarted")}>{t("adm.shop.startDelete")}</Button>
            </div>
          </> : <>
            <div className="badge warn" style={{ whiteSpace: "normal", padding: "10px 14px" }}>{t("adm.shop.deletingOn", { date: String(shop.delete_at).slice(0, 10) })}</div>
            <Badge tone={shop.export_downloaded_at ? "ok" : "warn"}>{shop.export_downloaded_at ? t("adm.shop.downloaded") : t("adm.shop.notDownloaded")}</Badge>
            <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
              <Button variant="secondary" loading={busy === "c"} onClick={() => run("c", () => api.post(`/admin/shops/${shop.id}/delete/cancel`), "adm.shop.deleteCancelled")}>{t("adm.shop.cancelDelete")}</Button>
              <Button variant="danger" loading={busy === "n"} disabled={!shop.export_downloaded_at && String(shop.delete_at) > new Date().toISOString()} onClick={() => { if (window.confirm(t("adm.shop.confirmDeleteNow"))) run("n", () => api.post(`/admin/shops/${shop.id}/delete/confirm`), "adm.shop.deleted", true); }}>{t("adm.shop.deleteNow")}</Button>
            </div>
          </>}
        </Section>
      </div>
    </Sheet>
  );
}

function Blocked() {
  const t = useT();
  const toast = useToast();
  const b = useApi("/admin/blocked");
  async function allow(x) {
    try { await api.delete(`/admin/blocked/${x.id}`); toast.show(t("adm.shop.unblocked")); b.reload(); } catch (e) { toast.error(e.message); }
  }
  return (
    <Card title={t("adm.shop.blocked")}>
      <p className="muted" style={{ marginTop: 0 }}>{t("adm.shop.blockedHelp")}</p>
      {!b.data ? <Skeleton h={50} /> : b.data.length === 0 ? <div className="muted">{t("adm.shop.noBlocked")}</div>
        : b.data.map((x) => <div key={x.id} className="row between" style={{ padding: "8px 0", borderBottom: "1px solid var(--border)", gap: 8 }}>
          <div style={{ minWidth: 0, overflowWrap: "anywhere" }}><b>{x.shop_name}</b><div className="muted" style={{ fontSize: 13 }} dir="ltr">{[x.phone_norm, x.email_norm].filter(Boolean).join(" · ")}</div></div>
          <Button size="sm" variant="secondary" onClick={() => allow(x)}>{t("adm.shop.unblock")}</Button></div>)}
    </Card>
  );
}

export default function Shops() {
  const t = useT();
  const toast = useToast();
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const shops = useApi(`/admin/shops?status=${status}&q=${encodeURIComponent(q.trim())}`);
  const [sel, setSel] = useState(null);
  const [add, setAdd] = useState(false);
  const [nf, setNf] = useState({ shop_name: "", login_id: "", password: "", city: "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const current = sel && (shops.data || []).find((s) => s.id === sel) || null;

  async function create(e) {
    e.preventDefault(); setErr(""); setBusy(true);
    try { await api.post("/admin/shops", nf); toast.show(t("admin.created")); setAdd(false); setNf({ shop_name: "", login_id: "", password: "", city: "" }); shops.reload(); }
    catch (x) { setErr(x.message); } finally { setBusy(false); }
  }
  return (
    <div className="page">
      <PageHeader title={t("adm.shops.title")} subtitle={t("adm.shops.sub")} actions={<Button icon="plus" onClick={() => { setErr(""); setAdd(true); }}>{t("admin.newShop")}</Button>} />
      <Segmented value={status} onChange={setStatus} label={t("adm.shops.status")} options={[{ value: "", label: t("adm.all") }, ...["pending", "active", "suspended", "blocked", "deleting"].map((k) => ({ value: k, label: t(`st.${k}`) }))]} />
      <div className="filters"><Input type="search" placeholder={t("adm.search")} aria-label={t("adm.search")} value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <Card style={{ padding: 0 }}>
        {shops.error && !shops.data ? <ErrorState error={shops.error} onRetry={shops.reload} /> : !shops.data ? <div style={{ padding: 20 }}><Skeleton h={140} /></div>
          : shops.data.length === 0 ? <EmptyState icon="store" title={t("adm.shops.none")} />
          : <div className="scroll-x"><table className="table" style={{ width: "100%" }}>
            <thead><tr><th>{t("admin.shop")}</th><th>{t("adm.shops.owner")}</th><th>{t("adm.shops.contact")}</th><th>{t("admin.plan")}</th><th>{t("adm.shops.status")}</th><th>{t("admin.voice")}</th><th>{t("admin.tokens")}</th><th /></tr></thead>
            <tbody>{shops.data.map((s) => (
              <tr key={s.id}><td><b>{s.name}</b><div className="muted" style={{ fontSize: 12 }}>{s.city}</div></td><td>{s.owner}</td><td dir="ltr">{s.contact}</td><td><Badge>{t(`plan.name.${s.plan}`)}</Badge></td>
                <td><StatusBadge status={s.status} /></td><td dir="ltr">{s.voice_used}</td><td dir="ltr">{(s.tokens_month || 0).toLocaleString("en")}</td>
                <td><Button size="sm" variant="secondary" icon="edit" onClick={() => setSel(s.id)} aria-label={`${t("adm.shops.manage")}: ${s.name}`}>{t("adm.shops.manage")}</Button></td></tr>))}</tbody>
          </table></div>}
      </Card>
      <Blocked />
      {current && <Manage key={current.id + current.status + current.plan} shop={current} onClose={() => setSel(null)} onChanged={() => shops.reload()} />}
      <Sheet open={add} onClose={() => setAdd(false)} title={t("admin.newShop")}>
        <form className="stack" onSubmit={create}>
          <Field label={t("admin.shop")}>{(p) => <Input {...p} value={nf.shop_name} onChange={(e) => setNf({ ...nf, shop_name: e.target.value })} autoFocus />}</Field>
          <Field label={t("admin.loginId")}>{(p) => <Input {...p} autoCapitalize="none" value={nf.login_id} onChange={(e) => setNf({ ...nf, login_id: e.target.value })} />}</Field>
          <Field label={t("auth.password")}>{(p) => <PasswordInput {...p} value={nf.password} onChange={(e) => setNf({ ...nf, password: e.target.value })} />}</Field>
          <Field label={t("admin.city")} error={err}>{(p) => <Input {...p} value={nf.city} onChange={(e) => setNf({ ...nf, city: e.target.value })} />}</Field>
          <Button type="submit" loading={busy} disabled={nf.shop_name.length < 2 || nf.login_id.length < 3 || nf.password.length < 6}>{t("common.save")}</Button>
        </form>
      </Sheet>
    </div>
  );
}
