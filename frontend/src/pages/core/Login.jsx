import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Button, Field, Input, PasswordInput, Icon, Toggle } from "../../ui";
import { useI18n, useT, LANGS } from "../../i18n";
import { isLoggedIn, login, signup } from "../../lib/session";
import "./core.css";

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/;

function strength(pw) {
  let s = 0;
  if (pw.length >= 6) s++;
  if (pw.length >= 9) s++;
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) s++;
  if (/\d/.test(pw) && /[^A-Za-z0-9]/.test(pw)) s++;
  return pw ? Math.max(1, s) : 0;
}

function Hero() {
  const t = useT();
  return (
    <div className="auth-hero">
      <div className="brand" style={{ color: "#fff", padding: 0 }}><span className="logo" style={{ background: "#fff", color: "#17613B" }}><Icon name="store" size={20} /></span>{t("app.name")}</div>
      <div className="hero-mid">
        <h2>{t("app.tagline")}</h2>
        <p className="hero-sub">{t("auth.heroSub")}</p>
        <ul>{["auth.features1", "auth.features2", "auth.features3"].map((k) => <li key={k}><span><Icon name="check" size={14} /></span>{t(k)}</li>)}</ul>
        <div className="hero-preview" aria-hidden="true">
          <div className="hp-voice"><Icon name="mic" size={16} />{t("auth.prev.voice")}</div>
          <div className="hp-grid">
            <div><small>{t("auth.prev.sales")}</small><b>Rs. 48,250</b><i className="up">+12%</i></div>
            <div><small>{t("auth.prev.udhaar")}</small><b>Rs. 126,400</b><i>14</i></div>
          </div>
          <div className="hp-chart"><small>{t("auth.prev.forecast")}</small>
            <div>{[38, 52, 44, 61, 58, 72, 66].map((h, i) => <span key={i} style={{ height: `${h}%`, animationDelay: `${i * 80}ms` }} />)}</div>
          </div>
        </div>
      </div>
      <small className="hero-foot">© 2026 Smart Dukandar AI · By M. Sarmad Usman</small>
    </div>
  );
}

export default function Login() {
  const t = useT();
  const nav = useNavigate();
  const { lang, setLang } = useI18n();
  const [mode, setMode2] = useState("in");
  const [f, setF] = useState({ login_id: "", password: "", remember: true, terms: false, shop_name: "", owner: "", contact: "", email: "", city: "" });
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const [top, setTop] = useState("");
  const [pending, setPending] = useState(false);
  const set = (k) => (e) => setF((s) => ({ ...s, [k]: e.target.value }));
  const pw = useMemo(() => strength(f.password), [f.password]);
  const pwLabel = ["", "weak", "fair", "good", "strong"][pw];

  const validate = () => {
    const e = {};
    if (mode === "in") {
      if (!f.login_id.trim()) e.login_id = t("auth.required");
      if (!f.password) e.password = t("auth.required");
    } else {
      if (f.shop_name.trim().length < 2) e.shop_name = t("auth.required");
      if (f.owner.trim().length < 2) e.owner = t("auth.required");
      if (f.contact.replace(/\D/g, "").length < 10) e.contact = t("auth.phoneBad");
      if (!EMAIL.test(f.email.trim())) e.email = t("auth.emailBad");
      if (f.password.length < 6) e.password = t("auth.min6");
      if (!f.terms) e.terms = t("legal.accept");
    }
    setErrors(e);
    return !Object.keys(e).length;
  };

  async function submit(ev) {
    ev.preventDefault();
    setTop("");
    if (!validate()) return;
    setBusy(true);
    try {
      if (mode === "in") await login(f.login_id.trim(), f.password, f.remember);
      else { const r = await signup({ shop_name: f.shop_name.trim(), owner: f.owner.trim(), contact: f.contact.trim(), email: f.email.trim(), city: f.city.trim(), password: f.password, accept_terms: true }, f.remember);
        if (r.pending) { setPending(true); return; } }
      if (mode === "in") nav("/dashboard", { replace: true });
      else if (isLoggedIn()) nav("/dashboard", { replace: true });
    } catch (e) {
      if (e.status === 409 && e.field === "contact") setErrors({ contact: t("auth.phoneTaken") });
      else if (e.status === 409 && e.field === "email") setErrors({ email: t("auth.emailTaken") });
      else if (e.status === 422 && e.field) setErrors({ [e.field]: e.field === "email" ? t("auth.emailBad") : t("auth.phoneBad") });
      else if (e.code === "blocked" && mode === "up") setTop(t("auth.err.blockedSignup"));
      else if (e.code && /^(pending_approval|suspended|blocked|account_deleting)$/.test(e.code)) setTop(t(`auth.err.${e.code}`));
      else setTop(e.status === 401 ? t("auth.invalid") : e.status ? e.message : t("auth.networkDown"));
    } finally { setBusy(false); }
  }

  const switchMode = () => { setMode2(mode === "in" ? "up" : "in"); setErrors({}); setTop(""); };
  const up = mode === "up";

  if (pending) return (
    <div className="auth">
      <Hero />
      <div className="auth-form">
        <div className="auth-card">
          <h1>{t("auth.pendingTitle")}</h1>
          <p className="muted auth-sub">{t("auth.pendingBody")}</p>
          <Button size="lg" block onClick={() => { setPending(false); setMode2("in"); setErrors({}); setTop(""); }}>{t("auth.pendingBack")}</Button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="auth">
      <Hero />
      <div className="auth-form">
        <div className={`auth-card ${up ? "wide" : ""}`}>
          <div className="auth-tools">
            <div className="mobile-brand brand" style={{ padding: 0 }}><span className="logo"><Icon name="store" size={18} /></span>{t("app.name")}</div>
            <select className="select" value={lang} onChange={(e) => setLang(e.target.value)} aria-label={t("top.language")}>{LANGS.map((l) => <option key={l} value={l}>{t(`lang.${l}`)}</option>)}</select>
          </div>
          <h1>{up ? t("auth.createAccount") : t("auth.signIn")}</h1>
          <p className="muted auth-sub">{up ? t("auth.createSub") : t("auth.signInSub")}</p>
          <form className="stack" onSubmit={submit} noValidate>
            {top && <div className="badge danger" role="alert" style={{ padding: "10px 14px", borderRadius: 12, whiteSpace: "normal" }}>{top}</div>}
            {up && <>
              <Field label={t("auth.shopName")} error={errors.shop_name}>{(p) => <Input {...p} value={f.shop_name} onChange={set("shop_name")} autoComplete="organization" autoFocus />}</Field>
              <div className="form-2">
                <Field label={t("auth.ownerName")} error={errors.owner}>{(p) => <Input {...p} value={f.owner} onChange={set("owner")} autoComplete="name" />}</Field>
                <Field label={`${t("auth.city")} (${t("common.optional")})`}>{(p) => <Input {...p} value={f.city} onChange={set("city")} autoComplete="address-level2" />}</Field>
              </div>
              <div className="form-2">
                <Field label={t("auth.phone")} error={errors.contact} hint={t("auth.phoneHint")}>{(p) => <Input {...p} value={f.contact} onChange={set("contact")} inputMode="tel" autoComplete="tel" placeholder="03XX XXXXXXX" />}</Field>
                <Field label={t("auth.email")} error={errors.email}>{(p) => <Input {...p} value={f.email} onChange={set("email")} inputMode="email" autoComplete="email" autoCapitalize="none" placeholder="name@gmail.com" />}</Field>
              </div>
            </>}
            {!up && <Field label={t("auth.loginId")} error={errors.login_id}>{(p) => <Input {...p} value={f.login_id} onChange={set("login_id")} autoComplete="username" autoCapitalize="none" autoFocus />}</Field>}
            <Field label={t("auth.password")} error={errors.password} hint={up && !f.password ? t("auth.passwordHint") : undefined}>{(p) => <PasswordInput {...p} value={f.password} onChange={set("password")} autoComplete={up ? "new-password" : "current-password"} />}</Field>
            {!up && <div style={{ textAlign: "end", marginTop: -6 }}><Link className="link-quiet" to="/forgot-password">{t("mail.forgotLink")}</Link></div>}
            {up && f.password && <div className={`pw-meter s${pw}`} aria-live="polite"><span><i /><i /><i /><i /></span><small>{t(`auth.strength.${pwLabel}`)}</small></div>}
            <label className="row" style={{ gap: 12, cursor: "pointer" }}>
              <Toggle checked={f.remember} onChange={(v) => setF((s) => ({ ...s, remember: v }))} label={t("auth.remember")} /><span>{t("auth.remember")}</span>
            </label>
            {up && <div>
              <label className="row" style={{ gap: 10, alignItems: "flex-start", cursor: "pointer" }}>
                <input type="checkbox" checked={f.terms} onChange={(e) => setF((s) => ({ ...s, terms: e.target.checked }))} style={{ marginTop: 4, width: 18, height: 18, accentColor: "var(--brand)" }} aria-describedby={errors.terms ? "terms-err" : undefined} />
                <span style={{ fontSize: 14 }}>{t("legal.agree")} <Link className="link-quiet" to="/terms" target="_blank">{t("legal.terms")}</Link> {t("legal.and")} <Link className="link-quiet" to="/privacy" target="_blank">{t("legal.privacy")}</Link></span>
              </label>
              {errors.terms && <div id="terms-err" role="alert" style={{ color: "var(--danger)", fontSize: 13, marginTop: 4 }}>{errors.terms}</div>}
            </div>}
            <Button type="submit" size="lg" block loading={busy}>{up ? t("auth.createAccount") : t("auth.signIn")}</Button>
          </form>
          <div className="auth-switch">
            <span className="muted">{up ? t("auth.haveAccount") : t("auth.noAccount")}</span>
            <button type="button" className="btn btn-ghost btn-sm" onClick={switchMode}>{up ? t("auth.signIn") : t("auth.createAccount")}</button>
          </div>
          <p className="auth-priv"><Icon name="lock" size={14} />{t("auth.privacy")}</p>
          <p className="auth-credit" dir="ltr">© 2026 Smart Dukandar AI · By M. Sarmad Usman</p>
        </div>
      </div>
    </div>
  );
}
