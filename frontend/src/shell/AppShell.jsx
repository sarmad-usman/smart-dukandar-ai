import "./shell.css";
import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { Icon, Avatar, Sheet } from "../ui";
import { useI18n, useT, LANGS } from "../i18n";
import { logout } from "../lib/session";
import { useMe } from "../lib/me";
import { rs } from "../lib/format";

export const NAV = [
  { to: "/dashboard", icon: "dashboard", key: "nav.dashboard", short: "nav.dashboard.short" },
  { to: "/counter", icon: "mic", key: "nav.counter", short: "nav.counter.short" },
  { to: "/udhaar", icon: "book", key: "nav.udhaar", short: "nav.udhaar.short" },
  { to: "/inventory", icon: "box", key: "nav.inventory", short: "nav.inventory.short" },
  { to: "/suppliers", icon: "truck", key: "nav.supplier" },
  { to: "/galla", icon: "wallet", key: "nav.galla" },
  { to: "/expenses", icon: "dollar", key: "nav.expenses" },
  { to: "/profit", icon: "trend", key: "nav.profit" },
  { to: "/insights", icon: "chart", key: "nav.insights" },
];
export const ADMIN_NAV = [
  { to: "/admin", end: true, icon: "dashboard", key: "adm.nav.overview" },
  { to: "/admin/registrations", icon: "user", key: "adm.nav.registrations" },
  { to: "/admin/shops", icon: "store", key: "adm.nav.shops" },
  { to: "/admin/plans", icon: "star", key: "adm.nav.plans" },
  { to: "/admin/insights", icon: "chart", key: "adm.nav.insights" },
  { to: "/admin/feedback", icon: "mail", key: "adm.nav.feedback" },
  { to: "/admin/system", icon: "gear", key: "adm.nav.system" },
  { to: "/admin/audit", icon: "file", key: "adm.nav.audit" },
];
const ADMIN_SECONDARY = [{ to: "/profile", icon: "user", key: "nav.profile" }, { to: "/settings", icon: "gear", key: "nav.settings" }];
const SECONDARY = [
  { to: "/profile", icon: "user", key: "nav.profile" },
  { to: "/settings", icon: "gear", key: "nav.settings" },
  { to: "/install", icon: "download", key: "nav.install" },
];

function useOutside(ref, close) {
  useEffect(() => {
    const h = (e) => { if (ref.current && !ref.current.contains(e.target)) close(); };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, [ref, close]);
}

function Sidebar({ me }) {
  const t = useT();
  const admin = !!me?.is_admin;
  const items = admin ? ADMIN_NAV : NAV;
  const limit = me?.voice_limit;
  return (
    <aside className="sidebar" aria-label={t("app.mainNav")}>
      <div className="brand"><span className="logo"><Icon name="store" size={20} /></span><span>{t("app.name")}</span></div>
      <nav className="nav">
        {items.map((n) => <NavLink key={n.to} to={n.to} end={n.end} title={t(n.key)}><Icon name={n.icon} /><span>{t(n.key)}</span></NavLink>)}
        <hr />
        {(admin ? ADMIN_SECONDARY : SECONDARY).map((n) => <NavLink key={n.to} to={n.to} title={t(n.key)}><Icon name={n.icon} /><span>{t(n.key)}</span></NavLink>)}
      </nav>
      {admin ? <div className="plan-card"><small>{t("adm.panel")}</small><b>{me?.shop_name}</b></div> : <Link to="/plan" className="plan-card">
        <small>{t("nav.plan")}</small>
        <b>{t(`plan.name.${me?.plan || "starter"}`)}</b>
        {limit != null && <><div className="plan-bar"><i style={{ width: `${Math.min(100, ((me?.voice_used || 0) / limit) * 100)}%` }} /></div><small>{me?.voice_used || 0}/{limit} {t("plan.voiceShort")}</small></>}
      </Link>}
    </aside>
  );
}

function Topbar({ me }) {
  const t = useT();
  const nav = useNavigate();
  const { lang, setLang } = useI18n();
  const [menu, setMenu] = useState(null);
  const ref = useRef(null);
  useOutside(ref, () => setMenu(null));
  const name = me?.owner || "";
  return (
    <header className="topbar" ref={ref}>
      <span className="shop">{me?.shop_name || t("app.name")}</span>
      <span className="spacer" />
      <div className="rel">
        <button className="chip" onClick={() => setMenu(menu === "lang" ? null : "lang")} aria-haspopup="menu" aria-expanded={menu === "lang"} aria-label={t("top.language")}>
          <Icon name="globe" size={16} />{lang === "ur" ? "اردو" : lang === "roman" ? "Roman" : "EN"}
        </button>
        {menu === "lang" && <div className="menu" role="menu">{LANGS.map((l) => <button key={l} role="menuitem" aria-current={l === lang} onClick={() => { setLang(l); setMenu(null); }}>{t(`lang.${l}`)}{l === lang && <Icon name="check" size={16} style={{ marginInlineStart: "auto" }} />}</button>)}</div>}
      </div>
      <div className="rel">
        <button className="iconbtn" onClick={() => setMenu(menu === "bell" ? null : "bell")} aria-label={t("top.notifications")} aria-expanded={menu === "bell"}><Icon name="bell" size={18} /></button>
        {menu === "bell" && <div className="menu" style={{ minWidth: 260, padding: 14 }}><div className="muted">{t("top.noNotifications")}</div></div>}
      </div>
      <button className="avatar-btn" onClick={() => nav("/profile")} aria-label={`${t("top.account")}: ${name}`} title={name}><Avatar name={name || me?.shop_name} size={40} /></button>
    </header>
  );
}

function Tabbar({ me }) {
  const t = useT();
  const [more, setMore] = useState(false);
  const loc = useLocation();
  useEffect(() => setMore(false), [loc.pathname]);
  const admin = !!me?.is_admin;
  const main = admin ? ADMIN_NAV.slice(0, 4) : NAV.slice(0, 4);
  const rest = admin ? [...ADMIN_NAV.slice(4), ...ADMIN_SECONDARY] : [...NAV.slice(4), ...SECONDARY, { to: "/plan", icon: "star", key: "nav.plan" }];
  return (
    <>
      <nav className="tabbar" aria-label={t("app.mainNav")}>
        {main.map((n) => <NavLink key={n.to} to={n.to} end={n.end}><Icon name={n.icon} size={22} /><span>{t(n.short || n.key)}</span></NavLink>)}
        <button onClick={() => setMore(true)} aria-label={t("nav.openMenu")}><Icon name="menu" size={22} /><span>{t("nav.more")}</span></button>
      </nav>
      <Sheet open={more} onClose={() => setMore(false)} title={t("nav.more")}>
        <div className="more-grid">
          {rest.map((n) => <Link key={n.to} to={n.to}><span className="ic"><Icon name={n.icon} /></span>{t(n.key)}</Link>)}
        </div>
        <button className="btn btn-danger btn-block" style={{ marginTop: 16 }} onClick={() => logout()}><Icon name="logout" size={18} />{t("auth.signOut")}</button>
      </Sheet>
    </>
  );
}

export default function AppShell() {
  const t = useT();
  const me = useMe();
  const [online, setOnline] = useState(navigator.onLine);
  useEffect(() => {
    const on = () => setOnline(true), off = () => setOnline(false);
    window.addEventListener("online", on); window.addEventListener("offline", off);
    return () => { window.removeEventListener("online", on); window.removeEventListener("offline", off); };
  }, []);
  return (
    <div className="app">
      <a className="skip" href="#main">{t("top.skip")}</a>
      <div className="rail-spacer" />
      <Sidebar me={me.data} />
      <div className="main">
        <Topbar me={me.data} />
        {!online && <div className="offline-bar" role="status">{t("common.offline")}</div>}
        <main id="main" className="content"><Outlet /></main>
      </div>
      <Tabbar me={me.data} />
    </div>
  );
}
