import { useEffect, useState } from "react";
import { Badge, Button, Card, ErrorState, Field, Input, PageHeader, Sheet, Skeleton, useToast, Icon } from "../../ui";
import { useT } from "../../i18n";
import { api } from "../../lib/api";
import { useApi } from "../../lib/useApi";
import { rs } from "../../lib/format";
import "./galla.css";

const int = (v) => { const n = Number(String(v).replace(/,/g, "")); return Number.isFinite(n) ? Math.round(n) : NaN; };

const DENOMS = [5000, 1000, 500, 100, 50, 20, 10, 5, 2, 1];

/** Count notes and coins: type how many of each, the total is worked out. */
function Counter({ onUse }) {
  const t = useT();
  const [n, setN] = useState({});
  const total = DENOMS.reduce((s, d) => s + d * (Number(n[d]) || 0), 0);
  return (
    <div className="stack" style={{ gap: 8 }}>
      <b>{t("gal2.countTitle")}</b>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(130px,1fr))", gap: 8 }}>
        {DENOMS.map((d) => (
          <label key={d} className="stack" style={{ gap: 2 }}><small className="muted">Rs. {d}</small>
            <Input aria-label={`Rs. ${d}`} inputMode="numeric" placeholder="0" value={n[d] ?? ""} onChange={(e) => setN({ ...n, [d]: e.target.value.replace(/\D/g, "").slice(0, 6) })} /></label>))}
      </div>
      <div className="row between"><span>{t("gal2.total")}</span><b dir="ltr" style={{ fontSize: 18 }}>{rs(total)}</b></div>
      <div className="row" style={{ gap: 8 }}><Button type="button" size="sm" onClick={() => onUse(total)} disabled={total <= 0}>{t("gal2.useTotal")}</Button><Button type="button" size="sm" variant="ghost" onClick={() => setN({})}>{t("gal2.reset")}</Button></div>
    </div>
  );
}

function Money({ label, value, setValue, ...rest }) {
  return <Field label={label}>{(x) => <Input {...x} inputMode="numeric" value={value} onChange={(e) => setValue(e.target.value)} {...rest} />}</Field>;
}

export default function Galla() {
  const t = useT();
  const toast = useToast();
  const cap = useApi("/capital");
  const [state, setState] = useState({ loading: true, data: null, notOpen: false, error: null });
  const [capVal, setCapVal] = useState("");
  const [openVal, setOpenVal] = useState("");
  const [counted, setCounted] = useState("");
  const [closing, setClosing] = useState(false);
  const [changeCap, setChangeCap] = useState(false);
  const [busy, setBusy] = useState("");
  const [closed, setClosed] = useState(null);
  const [editing, setEditing] = useState(null);   // "opening" | "counted"
  const [editVal, setEditVal] = useState("");

  const load = async () => {
    try { setState({ loading: false, data: await api.get("/galla/today"), notOpen: false, error: null }); }
    catch (e) { setState({ loading: false, data: null, notOpen: e.status === 400 || e.status === 404 || e.status === 422, error: e.status === 400 || e.status === 404 || e.status === 422 ? null : e }); }
  };
  useEffect(() => { load(); }, []); // eslint-disable-line

  async function saveCap(change = false) {
    const v = int(capVal);
    if (!(v >= 0)) return toast.error(t("galla.badNumber"));
    setBusy("cap");
    try { await api.post("/capital", { amount: v, change }); toast.show(t("galla.capSaved")); setChangeCap(false); setCapVal(""); cap.reload(); } catch (e) { toast.error(e.message); } finally { setBusy(""); }
  }
  async function openDay() {
    setBusy("open");
    try { const v = openVal === "" ? null : int(openVal); if (v !== null && !(v >= 0)) throw new Error(t("galla.badNumber")); await api.post("/galla/open", { opening_cash: v }); toast.show(t("galla.opened")); await load(); } catch (e) { toast.error(e.message); } finally { setBusy(""); }
  }
  async function closeDay() {
    const v = int(counted);
    if (!(v >= 0)) return toast.error(t("galla.badNumber"));
    setBusy("close");
    try { const r = await api.post("/galla/close", { counted_cash: v }); setClosed(r); setClosing(false); await load(); } catch (e) { toast.error(e.message); } finally { setBusy(""); }
  }

  async function saveEdit() {
    const v = int(editVal);
    if (!(v >= 0)) return toast.error(t("galla.badNumber"));
    setBusy("edit");
    try { await api.patch("/galla/today", editing === "opening" ? { opening_cash: v } : { counted_cash: v }); toast.show(t("gal2.updated")); setEditing(null); await load(); } catch (e) { toast.error(e.message); } finally { setBusy(""); }
  }
  async function reopen() {
    if (!window.confirm(t("gal2.confirmReopen"))) return;
    setBusy("reopen");
    try { await api.patch("/galla/today", { reopen: true }); toast.show(t("gal2.reopened")); setClosed(null); await load(); } catch (e) { toast.error(e.message); } finally { setBusy(""); }
  }

  if (cap.loading && !cap.data) return <div className="page"><Skeleton h={40} w="30%" /><Skeleton h={200} /></div>;
  if (cap.error && !cap.data) return <ErrorState error={cap.error} onRetry={cap.reload} />;

  if (cap.data && !cap.data.is_set) {
    return (
      <div className="page" style={{ maxWidth: 560 }}>
        <PageHeader title={t("galla.setupTitle")} subtitle={t("galla.setupSub")} />
        <Card className="setup-card">
          <div className="stack">
            <Money label={t("galla.capital")} value={capVal} setValue={setCapVal} autoFocus placeholder="60000" />
            <Button size="lg" loading={busy === "cap"} disabled={capVal === ""} onClick={() => saveCap(false)}>{t("galla.saveCapital")}</Button>
          </div>
        </Card>
      </div>
    );
  }

  const g = state.data;
  return (
    <div className="page">
      <PageHeader title={t("galla.title")} subtitle={t("galla.sub")} actions={<Button variant="secondary" size="sm" icon="refresh" onClick={load}>{t("common.retry")}</Button>} />
      {state.loading ? <Skeleton h={180} /> : state.error ? <ErrorState error={state.error} onRetry={load} /> : state.notOpen ? (
        <Card title={t("galla.openTitle")}>
          <div className="stack">
            <p className="muted">{t("galla.openHint")}</p>
            <Money label={t("galla.openingCash")} value={openVal} setValue={setOpenVal} placeholder={t("galla.auto")} />
            <Button size="lg" icon="check" loading={busy === "open"} onClick={openDay}>{t("galla.openDay")}</Button>
          </div>
        </Card>
      ) : g && (
        <>
          <Card className="galla-hero">
            <small>{t("galla.expected")}</small>
            <div className="big">{rs(g.expected_cash)}</div>
            <div className="row" style={{ marginTop: 8 }}><Badge tone={g.closed ? "neutral" : ""}>{g.closed ? t("galla.closed") : t("galla.openNow")}</Badge><small>{g.day}</small></div>
          </Card>
          <Card title={t("galla.breakdown")}>
            <div className="galla-lines">
              <div><span>{t("galla.openingCash")}</span><span>{rs(g.opening_cash)}</span></div>
              <div><span>+ {t("galla.cashSales")}</span><span>{rs(g.cash_sales)}</span></div>
              <div><span>+ {t("galla.recovered")}</span><span>{rs(g.udhaar_recovered)}</span></div>
              <div><span>− {t("galla.refunds")}</span><span>{rs(g.refunds)}</span></div>
              <div><span>− {t("galla.expenses")}</span><span>{rs(g.expenses)}</span></div>
              <div><span>= {t("galla.expected")}</span><span>{rs(g.expected_cash)}</span></div>
            </div>
            {g.closed && <div className="galla-lines" style={{ marginTop: 12 }}>
              <div><span>{t("galla.counted")}</span><span>{rs(g.counted_cash)}</span></div>
              <div className={`galla-diff ${g.difference === 0 ? "ok" : "bad"}`}><span>{t("galla.difference")}</span><span>{g.difference > 0 ? "+" : ""}{rs(g.difference)}</span></div>
            </div>}
          </Card>
          {!g.closed && <Button size="lg" icon="lock" onClick={() => { setCounted(""); setClosing(true); }}>{t("galla.closeDay")}</Button>}
          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
            <Button variant="secondary" size="sm" icon="edit" onClick={() => { setEditVal(String(g.opening_cash)); setEditing("opening"); }}>{t("gal2.editOpening")}</Button>
            {g.closed && <Button variant="secondary" size="sm" icon="edit" onClick={() => { setEditVal(String(g.counted_cash ?? "")); setEditing("counted"); }}>{t("gal2.editCounted")}</Button>}
            {g.closed && <Button variant="secondary" size="sm" icon="refresh" loading={busy === "reopen"} onClick={reopen}>{t("gal2.reopen")}</Button>}
          </div>
        </>
      )}
      {closed && (
        <Card title={t("galla.dayClosed")}>
          <div className={`galla-diff ${closed.difference === 0 ? "ok" : "bad"}`} style={{ fontWeight: 700, marginBottom: 8 }}>{closed.difference === 0 ? t("galla.matches") : `${t("galla.difference")}: ${closed.difference > 0 ? "+" : ""}${rs(closed.difference)}`}</div>
          {closed.profit && <pre style={{ whiteSpace: "pre-wrap", fontFamily: "inherit", margin: 0 }}>{closed.profit.text}</pre>}
        </Card>
      )}
      <Card title={t("galla.capitalTitle")}>
        <div className="row between"><div><div className="muted">{t("galla.capital")}</div><b style={{ fontSize: 20 }}>{rs(cap.data?.opening_capital)}</b></div>
          <Button size="sm" variant="secondary" icon="edit" onClick={() => { setCapVal(String(cap.data?.opening_capital ?? "")); setChangeCap(true); }}>{t("galla.changeCapital")}</Button></div>
      </Card>
      <Sheet open={closing} onClose={() => setClosing(false)} title={t("galla.closeDay")}>
        <div className="stack">
          <p className="muted">{t("galla.countHint")}</p>
          <Counter onUse={(v) => setCounted(String(v))} />
          <Money label={t("gal2.orType")} value={counted} setValue={setCounted} />
          <Button loading={busy === "close"} disabled={counted === ""} onClick={closeDay}>{t("common.confirm")}</Button>
        </div>
      </Sheet>
      <Sheet open={!!editing} onClose={() => setEditing(null)} title={editing === "opening" ? t("gal2.editOpening") : t("gal2.editCounted")}>
        <div className="stack">
          {editing === "opening" && <p className="muted">{t("gal2.openingHint")}</p>}
          {editing === "counted" && <Counter onUse={(v) => setEditVal(String(v))} />}
          <Money label={editing === "opening" ? t("galla.openingCash") : t("galla.counted")} value={editVal} setValue={setEditVal} autoFocus />
          <Button loading={busy === "edit"} disabled={editVal === ""} onClick={saveEdit}>{t("common.save")}</Button>
        </div>
      </Sheet>
      <Sheet open={changeCap} onClose={() => setChangeCap(false)} title={t("galla.changeCapital")}>
        <div className="stack">
          <Money label={t("galla.capital")} value={capVal} setValue={setCapVal} autoFocus />
          <Button loading={busy === "cap"} disabled={capVal === ""} onClick={() => saveCap(true)}>{t("common.save")}</Button>
        </div>
      </Sheet>
    </div>
  );
}
