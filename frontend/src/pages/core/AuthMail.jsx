import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Button, Field, Icon, Input, PasswordInput } from "../../ui";
import { useI18n, useT, LANGS } from "../../i18n";
import { post, logout } from "../../lib/session";
import { useMe } from "../../lib/me";
import "./core.css";

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/;

/** A small centred card used by every e-mail related screen. */
function Solo({ icon, tone = "", title, children, footer }) {
  const t = useT();
  const { lang, setLang } = useI18n();
  return (
    <div className="solo">
      <div className="solo-card">
        <div className="auth-tools">
          <div className="brand" style={{ padding: 0 }}><span className="logo"><Icon name="store" size={18} /></span>{t("app.name")}</div>
          <select className="select" value={lang} onChange={(e) => setLang(e.target.value)} aria-label={t("top.language")}>{LANGS.map((l) => <option key={l} value={l}>{t(`lang.${l}`)}</option>)}</select>
        </div>
        <span className={`solo-icon ${tone}`}><Icon name={icon} size={30} /></span>
        <h1>{title}</h1>
        {children}
        {footer}
        <p className="auth-credit" dir="ltr">© 2026 Smart Dukandar AI · By M. Sarmad Usman</p>
      </div>
    </div>
  );
}

/** Shown inside the app to a signed-in shop whose e-mail is not confirmed yet. */
export function VerifyPending() {
  const t = useT();
  const me = useMe();
  const [wait, setWait] = useState(0);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const email = me.data?.email || "";

  useEffect(() => {                       // the link may be opened on the phone: notice it here without a refresh
    const id = setInterval(() => me.reload(), 5000);
    const onVis = () => !document.hidden && me.reload();
    document.addEventListener("visibilitychange", onVis);
    return () => { clearInterval(id); document.removeEventListener("visibilitychange", onVis); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (wait <= 0) return; const id = setTimeout(() => setWait((w) => w - 1), 1000); return () => clearTimeout(id); }, [wait]);

  async function resend() {
    setBusy(true); setMsg("");
    try {
      const s = JSON.parse(localStorage.getItem("dukandar.session") || "{}");
      const r = await post("/auth/resend-verification", null, s.token);
      setMsg(r.mail_configured === false ? t("mail.notConfigured") : t("mail.sent"));
      setWait(60);
    } catch (e) { setMsg(e.status === 429 ? t("mail.wait") : e.message); setWait(60); } finally { setBusy(false); }
  }

  return (
    <Solo icon="mail" title={t("mail.checkTitle")}
      footer={<div className="auth-switch"><button type="button" className="btn btn-ghost btn-sm" onClick={() => logout()}><Icon name="logout" size={16} />{t("auth.signOut")}</button></div>}>
      <p className="muted solo-text">{t("mail.checkBody", { email })}</p>
      <ul className="solo-tips"><li>{t("mail.tipSpam")}</li><li>{t("mail.tipWrong")}</li></ul>
      {msg && <div className="notice ok" role="status">{msg}</div>}
      <Button size="lg" block loading={busy} disabled={wait > 0} onClick={resend} icon="send">{wait > 0 ? t("mail.resendIn", { s: wait }) : t("mail.resend")}</Button>
    </Solo>
  );
}

/** Opened from the link in the e-mail. */
export function VerifyEmailPage() {
  const t = useT();
  const nav = useNavigate();
  const [sp] = useSearchParams();
  const [state, setState] = useState("working");
  const [err, setErr] = useState("");
  const ran = useRef(false);
  useEffect(() => {
    if (ran.current) return; ran.current = true;      // the link is used once; React strict mode must not call it twice
    post(sp.get("change") ? "/auth/confirm-email-change" : "/auth/verify-email", { token: sp.get("token") || "" })
      .then(() => setState("ok")).catch((e) => { setErr(e.message); setState("bad"); });
  }, [sp]);
  return (
    <Solo icon={state === "ok" ? "check" : state === "bad" ? "x" : "mail"} tone={state === "ok" ? "ok" : state === "bad" ? "bad" : ""}
      title={state === "ok" ? t("mail.verifiedTitle") : state === "bad" ? t("mail.badTitle") : t("mail.verifying")}>
      {state === "ok" && <><p className="muted solo-text">{t("mail.verifiedBody")}</p><Button size="lg" block onClick={() => nav("/dashboard", { replace: true })}>{t("mail.continue")}</Button></>}
      {state === "bad" && <><p className="muted solo-text">{err || t("mail.badBody")}</p><Button size="lg" block onClick={() => nav("/dashboard", { replace: true })}>{t("mail.backToApp")}</Button></>}
    </Solo>
  );
}

export function ForgotPassword() {
  const t = useT();
  const [id, setId] = useState("");
  const [err, setErr] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  async function submit(ev) {
    ev.preventDefault(); setErr("");
    if (!id.trim()) return setErr(t("auth.required"));
    setBusy(true);
    try { await post("/auth/forgot-password", { identifier: id.trim() }); setDone(true); }
    catch (e) { setErr(e.status === 429 ? t("mail.wait") : e.status ? e.message : t("auth.networkDown")); } finally { setBusy(false); }
  }
  const back = <div className="auth-switch"><Link className="btn btn-ghost btn-sm" to="/login"><Icon name="chevL" size={16} />{t("mail.backToSignIn")}</Link></div>;
  if (done) return (
    <Solo icon="mail" tone="ok" title={t("mail.forgotSentTitle")} footer={back}>
      <p className="muted solo-text">{t("mail.forgotSentBody")}</p>
    </Solo>
  );
  return (
    <Solo icon="lock" title={t("mail.forgotTitle")} footer={back}>
      <p className="muted solo-text">{t("mail.forgotBody")}</p>
      <form className="stack" onSubmit={submit} noValidate>
        <Field label={t("mail.forgotField")} error={err}>{(p) => <Input {...p} value={id} onChange={(e) => setId(e.target.value)} autoComplete="username" autoCapitalize="none" autoFocus />}</Field>
        <Button type="submit" size="lg" block loading={busy}>{t("mail.sendLink")}</Button>
      </form>
    </Solo>
  );
}

export function ResetPassword() {
  const t = useT();
  const nav = useNavigate();
  const [sp] = useSearchParams();
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [err, setErr] = useState("");
  const [state, setState] = useState("form");
  const [busy, setBusy] = useState(false);
  const bad = useMemo(() => !sp.get("token"), [sp]);
  async function submit(ev) {
    ev.preventDefault(); setErr("");
    if (pw.length < 6) return setErr(t("auth.min6"));
    if (pw !== pw2) return setErr(t("mail.mismatch"));
    setBusy(true);
    try { await post("/auth/reset-password", { token: sp.get("token"), password: pw }); setState("ok"); }
    catch (e) { if (e.status === 400) setState("bad"); else setErr(e.status ? e.message : t("auth.networkDown")); } finally { setBusy(false); }
  }
  if (state === "ok") return (
    <Solo icon="check" tone="ok" title={t("mail.resetDoneTitle")}>
      <p className="muted solo-text">{t("mail.resetDoneBody")}</p>
      <Button size="lg" block onClick={() => { logout(); nav("/login", { replace: true }); }}>{t("auth.signIn")}</Button>
    </Solo>
  );
  if (state === "bad" || bad) return (
    <Solo icon="x" tone="bad" title={t("mail.badTitle")}>
      <p className="muted solo-text">{t("mail.resetBadBody")}</p>
      <Link className="btn btn-primary btn-lg btn-block" to="/forgot-password">{t("mail.askAgain")}</Link>
    </Solo>
  );
  return (
    <Solo icon="lock" title={t("mail.resetTitle")}>
      <p className="muted solo-text">{t("mail.resetBody")}</p>
      <form className="stack" onSubmit={submit} noValidate>
        <Field label={t("mail.newPassword")} error={err}>{(p) => <PasswordInput {...p} value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="new-password" autoFocus />}</Field>
        <Field label={t("mail.repeatPassword")}>{(p) => <PasswordInput {...p} value={pw2} onChange={(e) => setPw2(e.target.value)} autoComplete="new-password" />}</Field>
        <Button type="submit" size="lg" block loading={busy}>{t("mail.savePassword")}</Button>
      </form>
    </Solo>
  );
}

export { EMAIL };
