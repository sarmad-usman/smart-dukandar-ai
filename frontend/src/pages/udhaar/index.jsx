import { useMemo, useState } from "react";
import { Link, Route, Routes, useNavigate, useParams } from "react-router-dom";
import { Avatar, Badge, Button, Card, EmptyState, ErrorState, Field, Icon, Input, PageHeader, Segmented, Sheet, Skeleton, Stat, useToast } from "../../ui";
import { useT, useI18n } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { api } from "../../lib/api";
import { rs, dayLabel, timeLabel } from "../../lib/format";
import "./udhaar.css";

const TONE = { High: "danger", Medium: "warn", Safe: "" };
const RISK_KEY = { High: "udhaar.risk.high", Medium: "udhaar.risk.medium", Safe: "udhaar.risk.safe" };

function List() {
  const t = useT();
  const nav = useNavigate();
  const toast = useToast();
  const cust = useApi("/customers");
  const risk = useApi("/insights/risk");
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("all");
  const [adding, setAdding] = useState(false);
  const [f, setF] = useState({ name: "", phone: "", area: "", limit: "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const riskMap = useMemo(() => Object.fromEntries((risk.data || []).map((r) => [r.customer_id, r])), [risk.data]);
  const rows = useMemo(() => (cust.data || []).filter((c) => {
    if (q && !(`${c.name} ${c.code} ${c.area || ""}`.toLowerCase().includes(q.toLowerCase()))) return false;
    if (filter === "due") return c.balance > 0;
    if (filter === "high") return riskMap[c.code]?.risk === "High";
    return true;
  }).sort((a, b) => b.balance - a.balance), [cust.data, q, filter, riskMap]);
  const total = (cust.data || []).reduce((s, c) => s + c.balance, 0);
  const dueCount = (cust.data || []).filter((c) => c.balance > 0).length;
  const highCount = Object.values(riskMap).filter((r) => r.risk === "High").length;

  async function add(e) {
    e.preventDefault(); setErr("");
    if (f.name.trim().length < 2) return setErr(t("udhaar.nameRequired"));
    setBusy(true);
    try {
      await api.tool("manage_credit", { action: "add_customer", customer_name: f.name.trim(), phone: f.phone, area: f.area || undefined, credit_limit: f.limit ? Number(f.limit) : undefined });
      toast.show(t("udhaar.added")); setAdding(false); setF({ name: "", phone: "", area: "", limit: "" });
      cust.reload(); risk.reload();
    } catch (x) { setErr(x.message); } finally { setBusy(false); }
  }

  return (
    <div className="page">
      <PageHeader title={t("udhaar.title")} subtitle={t("udhaar.sub")} actions={<Button icon="plus" onClick={() => { setErr(""); setAdding(true); }}>{t("udhaar.addCustomer")}</Button>} />
      <div className="summary">
        <Card><Stat label={t("udhaar.totalOutstanding")} value={rs(total)} /></Card>
        <Card><Stat label={t("udhaar.customersDue")} value={dueCount} /></Card>
        <Card><Stat label={t("udhaar.highRisk")} value={highCount} tone={highCount ? "bad" : undefined} hint={<>{t("model.badge")} · {t("udhaar.riskModel")}</>} /></Card>
      </div>
      <div className="filters">
        <Input type="search" placeholder={t("common.search")} aria-label={t("common.search")} value={q} onChange={(e) => setQ(e.target.value)} />
        <Segmented label={t("udhaar.filter")} value={filter} onChange={setFilter} options={[{ value: "all", label: t("udhaar.f.all") }, { value: "due", label: t("udhaar.f.due") }, { value: "high", label: t("udhaar.f.high") }]} />
      </div>
      {cust.error && !cust.data ? <ErrorState error={cust.error} onRetry={cust.reload} />
        : !cust.data ? <div className="list-grid">{[1, 2, 3, 4].map((i) => <Skeleton key={i} h={72} style={{ borderRadius: 18 }} />)}</div>
        : rows.length === 0 ? <EmptyState icon="book" title={t("udhaar.empty")} />
        : <div className="list-grid">{rows.map((c) => {
          const r = riskMap[c.code];
          return (
            <button key={c.id} className="list-item" onClick={() => nav(`/udhaar/${c.code}`)}>
              <Avatar name={c.name} size={44} />
              <span className="grow"><b>{c.name}</b><small className="muted">{c.code}{c.area ? ` · ${c.area}` : ""}</small></span>
              <span style={{ textAlign: "end" }}>
                <span className={`amt ${c.balance > 0 ? "pos" : ""}`}>{rs(c.balance)}</span>
                <span style={{ display: "block", marginTop: 4 }}>{r && <Badge tone={TONE[r.risk]}>{t(RISK_KEY[r.risk])}</Badge>}</span>
              </span>
            </button>
          );
        })}</div>}
      <Sheet open={adding} onClose={() => setAdding(false)} title={t("udhaar.addCustomer")}>
        <form className="stack" onSubmit={add}>
          <Field label={t("udhaar.name")}>{(p) => <Input {...p} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} autoFocus />}</Field>
          <Field label={t("udhaar.phone")} hint={t("udhaar.phoneHint")}>{(p) => <Input {...p} inputMode="tel" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} />}</Field>
          <Field label={`${t("udhaar.area")} (${t("common.optional")})`}>{(p) => <Input {...p} value={f.area} onChange={(e) => setF({ ...f, area: e.target.value })} />}</Field>
          <Field label={`${t("udhaar.limit")} (${t("common.optional")})`} error={err}>{(p) => <Input {...p} inputMode="numeric" value={f.limit} onChange={(e) => setF({ ...f, limit: e.target.value.replace(/\D/g, "") })} />}</Field>
          <Button type="submit" loading={busy} disabled={!f.name || !f.phone}>{t("common.save")}</Button>
        </form>
      </Sheet>
    </div>
  );
}

function Detail() {
  const { code } = useParams();
  const t = useT();
  const { lang } = useI18n();
  const toast = useToast();
  const cust = useApi("/customers");
  const risk = useApi("/insights/risk");
  const hist = useApi(`/customers/${code}/ledger`);
  const [sheet, setSheet] = useState(null);
  const [val, setVal] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [stmt, setStmt] = useState(null);
  const [stLang, setStLang] = useState(lang === "en" ? "en" : "ur");
  const [days, setDays] = useState(7);

  const c = (cust.data || []).find((x) => x.code === code);
  const r = (risk.data || []).find((x) => x.customer_id === code);
  if (cust.error && !cust.data) return <ErrorState error={cust.error} onRetry={cust.reload} />;
  if (!cust.data) return <div className="stack"><Skeleton h={40} w="40%" /><Skeleton h={200} /></div>;
  if (!c) return <EmptyState icon="user" title={t("udhaar.notFound")} action={<Link className="btn btn-secondary btn-sm" to="/udhaar">{t("common.back")}</Link>} />;

  const open = (k, v = "") => { setSheet(k); setVal(v); setErr(""); };
  async function run(args, ok) {
    setBusy(true); setErr("");
    try { await api.tool("manage_credit", { customer_id: code, ...args }); toast.show(ok); setSheet(null); cust.reload(); risk.reload(); hist.reload(); }
    catch (x) { setErr(x.message); } finally { setBusy(false); }
  }
  async function loadStmt(l = stLang, d = days) {
    setSheet("stmt"); setStmt(null); setErr("");
    try { const out = await api.tool("generate_statement", { customer_id: code, days: d, lang: l }); setStmt(out); } catch (x) { setErr(x.message); }
  }
  const waLink = (text) => {
    let d = (c.phone || "").replace(/\D/g, ""); if (d.startsWith("0")) d = "92" + d.slice(1);
    return `https://wa.me/${d}?text=${encodeURIComponent(text)}`;
  };
  const reminder = () => {
    const text = stLang === "en" ? `Hello ${c.name}, your balance at our shop is ${rs(c.balance)}. Please pay when convenient. Thank you.` : `Assalam o Alaikum ${c.name}, hamari dukan ka aap ka baqi udhaar ${rs(c.balance)} hai. Meherbani karke ada kar dein. Shukriya.`;
    window.open(waLink(text), "_blank", "noopener");
  };
  const numVal = Number(val);
  return (
    <div className="page">
      <div><Link to="/udhaar" className="back"><Icon name="chevL" size={18} />{t("udhaar.title")}</Link></div>
      <Card>
        <div className="row" style={{ gap: 16, flexWrap: "nowrap" }}>
          <Avatar name={c.name} size={60} />
          <div style={{ minWidth: 0, flex: 1 }}><h2>{c.name}</h2><div className="muted">{c.code}{c.area ? ` · ${c.area}` : ""}</div><div className="muted">{c.phone}</div></div>
          {r && <Badge tone={TONE[r.risk]}>{t(RISK_KEY[r.risk])}</Badge>}
        </div>
      </Card>
      <div className="summary">
        <Card><Stat label={t("udhaar.balance")} value={rs(c.balance)} tone={c.balance > 0 ? "bad" : undefined} /></Card>
        <Card><Stat label={t("udhaar.limit")} value={rs(c.credit_limit)} /></Card>
        <Card><Stat label={t("udhaar.available")} value={rs(Math.max(0, c.credit_limit - c.balance))} /></Card>
      </div>
      <div className="row">
        <Button icon="dollar" disabled={c.balance <= 0} onClick={() => open("pay")}>{t("udhaar.receive")}</Button>
        <Button variant="secondary" icon="file" onClick={() => loadStmt()}>{t("udhaar.statement")}</Button>
        <Button variant="secondary" icon="send" disabled={c.balance <= 0} onClick={reminder}>{t("udhaar.remind")}</Button>
        <Button variant="secondary" icon="edit" onClick={() => open("limit", String(c.credit_limit))}>{t("udhaar.setLimit")}</Button>
        <Button variant="secondary" icon="phone" onClick={() => open("phone")}>{t("udhaar.changePhone")}</Button>
      </div>
      {r && <Card title={<>{t("udhaar.riskWhy")} <Badge tone="info">{t("model.badge")}</Badge></>}>
        {r.reasons?.length ? <ul style={{ margin: 0, paddingInlineStart: 20 }}>{r.reasons.map((x, i) => <li key={i}>{x}</li>)}</ul> : <span className="muted">{t("udhaar.noReasons")}</span>}
      </Card>}

      <Card title={t("udhaar.history")}>
        {!hist.data?.length ? <span className="muted">{t("udhaar.historyEmpty")}</span> : (
          <div className="stack" style={{ gap: 0 }}>
            {hist.data.map((e) => (
              <div key={e.id} className="row" style={{ justifyContent: "space-between", padding: "10px 0", borderBottom: "1px solid var(--border, #e6e2d8)" }}>
                <div>
                  <strong>{t(`udhaar.kind.${e.kind}`)}</strong>
                  <div className="muted">{dayLabel(e.created_at)} {new Date(e.created_at).getFullYear()} · {timeLabel(e.created_at)}</div>
                </div>
                <strong style={{ color: e.kind === "udhaar" ? "var(--bad, #b3261e)" : "var(--good, #17613B)" }}>{e.kind === "udhaar" ? "+" : "−"}{rs(e.amount)}</strong>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Sheet open={sheet === "pay"} onClose={() => setSheet(null)} title={t("udhaar.receive")}>
        <form className="stack" onSubmit={(e) => { e.preventDefault(); run({ action: "payment", amount: numVal }, t("udhaar.received")); }}>
          <Field label={t("udhaar.amount")} hint={`${t("udhaar.balance")}: ${rs(c.balance)}`} error={err || (numVal > c.balance ? t("udhaar.tooMuch") : "")}>{(p) => <Input {...p} inputMode="numeric" autoFocus value={val} onChange={(e) => setVal(e.target.value.replace(/\D/g, ""))} />}</Field>
          <div className="row"><Button type="button" variant="secondary" size="sm" onClick={() => setVal(String(c.balance))}>{t("udhaar.full")}</Button></div>
          <Button type="submit" loading={busy} disabled={!numVal || numVal > c.balance}>{t("common.confirm")}</Button>
        </form>
      </Sheet>
      <Sheet open={sheet === "limit"} onClose={() => setSheet(null)} title={t("udhaar.setLimit")}>
        <form className="stack" onSubmit={(e) => { e.preventDefault(); run({ action: "set_limit", credit_limit: numVal }, t("common.saved")); }}>
          <Field label={t("udhaar.limit")} error={err}>{(p) => <Input {...p} inputMode="numeric" autoFocus value={val} onChange={(e) => setVal(e.target.value.replace(/\D/g, ""))} />}</Field>
          <Button type="submit" loading={busy} disabled={val === ""}>{t("common.save")}</Button>
        </form>
      </Sheet>
      <Sheet open={sheet === "phone"} onClose={() => setSheet(null)} title={t("udhaar.changePhone")}>
        <form className="stack" onSubmit={(e) => { e.preventDefault(); run({ action: "update_phone", phone: val }, t("common.saved")); }}>
          <Field label={t("udhaar.phone")} hint={t("udhaar.phoneChangeHint")} error={err}>{(p) => <Input {...p} inputMode="tel" autoFocus value={val} onChange={(e) => setVal(e.target.value)} />}</Field>
          <Button type="submit" loading={busy} disabled={val.replace(/\D/g, "").length < 10}>{t("common.save")}</Button>
        </form>
      </Sheet>
      <Sheet open={sheet === "stmt"} onClose={() => setSheet(null)} title={t("udhaar.statement")}>
        <div className="stack">
          <div className="row">
            <Segmented label="lang" value={stLang} onChange={(l) => { setStLang(l); loadStmt(l, days); }} options={[{ value: "ur", label: "Roman Urdu" }, { value: "en", label: "English" }]} />
            <Segmented label="days" value={days} onChange={(d) => { setDays(d); loadStmt(stLang, d); }} options={[7, 30, 90].map((d) => ({ value: d, label: `${d}d` }))} />
          </div>
          {err ? <div className="err" style={{ color: "var(--danger)" }}>{err}</div> : !stmt ? <Skeleton h={160} /> : <div className="stmt" dir="auto">{stmt.text}</div>}
          {stmt && <div className="row">
            <Button icon="send" onClick={() => window.open(waLink(stmt.text), "_blank", "noopener")}>{t("udhaar.sendWhatsapp")}</Button>
            <Button variant="secondary" onClick={async () => { try { await navigator.clipboard.writeText(stmt.text); toast.show(t("udhaar.copied")); } catch { toast.error(t("common.error")); } }}>{t("udhaar.copy")}</Button>
          </div>}
        </div>
      </Sheet>
    </div>
  );
}

export default function Udhaar() {
  return <Routes><Route index element={<List />} /><Route path=":code" element={<Detail />} /></Routes>;
}
