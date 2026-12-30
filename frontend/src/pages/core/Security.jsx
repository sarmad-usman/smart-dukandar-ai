import { useState } from "react";
import { Badge, Button, Card, ErrorState, Field, Input, PageHeader, PasswordInput, Sheet, Skeleton, useToast } from "../../ui";
import { useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { useMe } from "../../lib/me";
import { api } from "../../lib/api";
import { logout, setToken } from "../../lib/session";
import "./core.css";

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/;

/** "Chrome on Android" style label from a user agent string. */
function device(ua = "") {
  const os = /Android/i.test(ua) ? "Android" : /iPhone|iPad/i.test(ua) ? "iPhone" : /Windows/i.test(ua) ? "Windows" : /Mac OS/i.test(ua) ? "Mac" : /Linux/i.test(ua) ? "Linux" : "";
  const br = /Edg\//.test(ua) ? "Edge" : /Chrome\//.test(ua) ? "Chrome" : /Firefox\//.test(ua) ? "Firefox" : /Safari\//.test(ua) ? "Safari" : "";
  return [br, os].filter(Boolean).join(" · ") || ua.slice(0, 40) || "?";
}

export default function Security() {
  const t = useT();
  const toast = useToast();
  const me = useMe();
  const sec = useApi("/me/security");
  const [sheet, setSheet] = useState(null);       // "email" | "delete"
  const [f, setF] = useState({ email: "", password: "", confirm: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState("");
  const open = (k) => { setErr(""); setF({ email: "", password: "", confirm: "" }); setSheet(k); };

  async function everywhere() {
    if (!window.confirm(t("sec.everywhereAsk"))) return;
    setBusy("out");
    try { const r = await api.post("/me/sign-out-everywhere"); setToken(r.token); toast.show(t("sec.everywhereDone")); sec.reload(); }
    catch (x) { toast.error(x.message); } finally { setBusy(""); }
  }
  async function exportAll() {
    setBusy("exp");
    try { await api.download("/me/export", "smart-dukandar-data.zip"); toast.show(t("sec.exported")); }
    catch (x) { toast.error(x.status === 429 ? t("sec.exportLimit") : x.message); } finally { setBusy(""); }
  }
  async function changeEmail(e) {
    e.preventDefault(); setErr("");
    if (!EMAIL.test(f.email.trim())) return setErr(t("auth.emailBad"));
    setBusy("email");
    try { await api.post("/me/email", { email: f.email.trim(), password: f.password }); setSheet(null); toast.show(t("sec.emailSent")); sec.reload(); }
    catch (x) { setErr(x.message); } finally { setBusy(""); }
  }
  async function del(e) {
    e.preventDefault(); setErr("");
    setBusy("del");
    try { await api.post("/me/delete", { password: f.password, confirm: f.confirm.trim() }); logout(); }
    catch (x) { setErr(x.message); setBusy(""); }
  }

  return (
    <div className="page" style={{ maxWidth: 860 }}>
      <PageHeader title={t("sec.title")} subtitle={t("sec.sub")} />
      <div className="stack">
        <Card title={t("sec.logins")}>
          <p className="muted" style={{ marginTop: 0 }}>{t("sec.loginsSub")}</p>
          {sec.error && !sec.data ? <ErrorState error={sec.error} onRetry={sec.reload} /> : !sec.data ? <Skeleton h={120} />
            : sec.data.events.length === 0 ? <div className="muted">{t("sec.noLogins")}</div>
            : <div className="scroll-x"><table className="table" style={{ width: "100%" }}>
              <thead><tr><th>{t("sec.when")}</th><th>{t("sec.device")}</th><th>{t("sec.result")}</th></tr></thead>
              <tbody>{sec.data.events.map((e, i) => <tr key={i}><td dir="ltr">{String(e.created_at).replace("T", " ").slice(0, 16)}</td><td>{device(e.agent)}</td>
                <td><Badge tone={e.ok ? "ok" : "danger"}>{e.ok ? t("sec.okLogin") : t("sec.failLogin")}</Badge></td></tr>)}</tbody>
            </table></div>}
          <div className="row" style={{ marginTop: 14 }}>
            <Button variant="secondary" icon="logout" loading={busy === "out"} onClick={everywhere}>{t("sec.everywhere")}</Button>
          </div>
          <p className="muted" style={{ fontSize: 13, marginBottom: 0 }}>{t("sec.everywhereHint")}</p>
        </Card>

        <Card title={t("sec.emailTitle")}>
          <div className="row between" style={{ flexWrap: "wrap", gap: 10 }}>
            <div><b dir="ltr">{me.data?.email || "-"}</b>
              {sec.data?.pending_email && <div className="muted" style={{ fontSize: 13 }}>{t("sec.pending", { e: sec.data.pending_email })}</div>}</div>
            <Button variant="secondary" icon="mail" onClick={() => open("email")}>{t("sec.changeEmail")}</Button>
          </div>
        </Card>

        <Card title={t("sec.dataTitle")}>
          <p className="muted" style={{ marginTop: 0 }}>{t("sec.dataSub")}</p>
          <Button variant="secondary" icon="download" loading={busy === "exp"} onClick={exportAll}>{t("sec.export")}</Button>
        </Card>

        {!me.data?.is_admin && <Card title={t("sec.dangerTitle")}>
          <p className="muted" style={{ marginTop: 0 }}>{t("sec.dangerSub")}</p>
          <Button variant="danger" icon="trash" onClick={() => open("delete")}>{t("sec.delete")}</Button>
        </Card>}
      </div>

      <Sheet open={sheet === "email"} onClose={() => setSheet(null)} title={t("sec.changeEmail")}>
        <form className="stack" onSubmit={changeEmail}>
          <p className="muted" style={{ margin: 0 }}>{t("sec.emailNote")}</p>
          <Field label={t("sec.newEmail")}>{(p) => <Input {...p} value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} inputMode="email" autoCapitalize="none" autoFocus />}</Field>
          <Field label={t("auth.password")} error={err}>{(p) => <PasswordInput {...p} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} autoComplete="current-password" />}</Field>
          <Button type="submit" loading={busy === "email"} disabled={!f.email || !f.password}>{t("sec.sendLink")}</Button>
        </form>
      </Sheet>
      <Sheet open={sheet === "delete"} onClose={() => setSheet(null)} title={t("sec.delete")}>
        <form className="stack" onSubmit={del}>
          <p style={{ margin: 0 }}>{t("sec.deleteWarn")}</p>
          <Field label={t("auth.password")}>{(p) => <PasswordInput {...p} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} autoComplete="current-password" />}</Field>
          <Field label={t("sec.typeDelete")} error={err}>{(p) => <Input {...p} dir="ltr" value={f.confirm} onChange={(e) => setF({ ...f, confirm: e.target.value })} placeholder="DELETE" autoCapitalize="characters" />}</Field>
          <Button type="submit" variant="danger" loading={busy === "del"} disabled={!f.password || f.confirm.trim() !== "DELETE"}>{t("sec.deleteNow")}</Button>
        </form>
      </Sheet>
    </div>
  );
}
