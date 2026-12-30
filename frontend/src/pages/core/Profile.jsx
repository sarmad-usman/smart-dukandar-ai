import { useEffect, useState } from "react";
import { Avatar, Button, Card, Field, Input, PageHeader, PasswordInput, Sheet, Skeleton, useToast, ErrorState } from "../../ui";
import { useT } from "../../i18n";
import { useMe } from "../../lib/me";
import { api } from "../../lib/api";
import { logout, login, setToken } from "../../lib/session";
import { dayLabel } from "../../lib/format";

export default function Profile() {
  const t = useT();
  const toast = useToast();
  const me = useMe();
  const d = me.data;
  const [f, setF] = useState({ shop_name: "", owner: "", city: "" });
  const [busy, setBusy] = useState(false);
  const [pw, setPw] = useState(null);
  const [ct, setCt] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { if (d) setF({ shop_name: d.shop_name, owner: d.owner, city: d.city || "" }); }, [d]);
  if (me.error && !d) return <ErrorState error={me.error} onRetry={me.reload} />;
  if (!d) return <div className="stack"><Skeleton h={40} w="30%" /><Skeleton h={220} /></div>;
  const dirty = f.shop_name !== d.shop_name || f.owner !== d.owner || (f.city || "") !== (d.city || "");
  const valid = f.shop_name.trim().length >= 2 && f.owner.trim().length >= 2;

  async function save(e) {
    e.preventDefault();
    if (!valid) return;
    setBusy(true);
    try { await api.patch("/me", f); await me.reload(); toast.show(t("profile.saved")); } catch (x) { toast.error(x.message); } finally { setBusy(false); }
  }
  async function changePw(e) {
    e.preventDefault(); setErr("");
    if (pw.new.length < 6) return setErr(t("profile.min6"));
    try { const r = await api.post("/me/password", { current: pw.current, new: pw.new }); setToken(r.token); setPw(null); toast.show(t("profile.passwordChanged")); } catch (x) { setErr(x.message); }
  }
  async function changeContact(e) {
    e.preventDefault(); setErr("");
    try {
      await api.post("/me/contact", { contact: ct.contact, password: ct.password });
      await login(ct.contact.trim().toLowerCase(), ct.password, true);
      setCt(null); await me.reload(); toast.show(t("profile.contactChanged"));
    } catch (x) { setErr(x.message); }
  }

  return (
    <div className="page">
      <PageHeader title={t("profile.title")} subtitle={t("profile.sub")} />
      <Card>
        <div className="row" style={{ gap: 16, marginBottom: 20 }}>
          <Avatar name={d.owner} size={64} />
          <div><h2>{d.owner}</h2><div className="muted">{d.shop_name} · {d.city}</div><div className="muted" style={{ fontSize: 13 }}>{t("profile.since")}: {dayLabel(d.created_at)}</div></div>
        </div>
        <form className="grid cols-2" onSubmit={save}>
          <Field label={t("profile.shop")}>{(p) => <Input {...p} value={f.shop_name} onChange={(e) => setF({ ...f, shop_name: e.target.value })} />}</Field>
          <Field label={t("profile.owner")}>{(p) => <Input {...p} value={f.owner} onChange={(e) => setF({ ...f, owner: e.target.value })} />}</Field>
          <Field label={t("profile.city")}>{(p) => <Input {...p} value={f.city} onChange={(e) => setF({ ...f, city: e.target.value })} />}</Field>
          <Field label={t("profile.contact")}>{(p) => <Input {...p} value={d.contact} readOnly />}</Field>
          <div className="row" style={{ gridColumn: "1 / -1" }}>
            <Button type="submit" loading={busy} disabled={!dirty || !valid}>{t("common.save")}</Button>
          </div>
        </form>
      </Card>
      <Card title={t("profile.security")}>
        <div className="row">
          <Button variant="secondary" icon="lock" onClick={() => { setErr(""); setPw({ current: "", new: "" }); }}>{t("profile.changePassword")}</Button>
          <Button variant="secondary" icon="phone" onClick={() => { setErr(""); setCt({ contact: "", password: "" }); }}>{t("profile.changeContact")}</Button>
          <Button variant="danger" icon="logout" onClick={() => logout()}>{t("profile.signOutAll")}</Button>
        </div>
      </Card>
      <Sheet open={!!pw} onClose={() => setPw(null)} title={t("profile.changePassword")}>
        {pw && <form className="stack" onSubmit={changePw}>
          <Field label={t("profile.currentPassword")}>{(p) => <PasswordInput {...p} value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} autoComplete="current-password" />}</Field>
          <Field label={t("profile.newPassword")} error={err}>{(p) => <PasswordInput {...p} value={pw.new} onChange={(e) => setPw({ ...pw, new: e.target.value })} autoComplete="new-password" />}</Field>
          <Button type="submit" disabled={!pw.current || !pw.new}>{t("common.save")}</Button>
        </form>}
      </Sheet>
      <Sheet open={!!ct} onClose={() => setCt(null)} title={t("profile.changeContact")}>
        {ct && <form className="stack" onSubmit={changeContact}>
          <p className="muted">{t("profile.changeContactHint")}</p>
          <Field label={t("profile.newContact")}>{(p) => <Input {...p} inputMode="tel" value={ct.contact} onChange={(e) => setCt({ ...ct, contact: e.target.value })} />}</Field>
          <Field label={t("auth.password")} error={err}>{(p) => <PasswordInput {...p} value={ct.password} onChange={(e) => setCt({ ...ct, password: e.target.value })} />}</Field>
          <Button type="submit" disabled={ct.contact.length < 5 || !ct.password}>{t("common.save")}</Button>
        </form>}
      </Sheet>
    </div>
  );
}
