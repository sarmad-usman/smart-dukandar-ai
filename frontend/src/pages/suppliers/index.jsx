import { useMemo, useState } from "react";
import { Route, Routes, useNavigate, useParams, Link } from "react-router-dom";
import { Avatar, Badge, Button, Card, EmptyState, ErrorState, Field, Icon, Input, PageHeader, Segmented, Sheet, Skeleton, Stat, useToast } from "../../ui";
import { useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { api } from "../../lib/api";
import { rs, dayLabel } from "../../lib/format";
import "../udhaar/udhaar.css";

const BLANK = { item: "", qty: "", unit: "", rate: "" };
const METHODS = ["", "cash", "bank", "wallet", "other"];
const lineAmount = (l) => Math.round((Number(l.qty) || 0) * (Number(l.rate) || 0));
const filled = (l) => l.item.trim() || l.qty !== "" || l.rate !== "";

/** Add or edit one supplier entry. A bill can list the goods (item, quantity, rate); the total is then worked out. */
function EntrySheet({ open, onClose, supplier, entry, onDone }) {
  const t = useT();
  const toast = useToast();
  const editing = !!entry;
  const init = () => ({
    supplier: entry?.supplier || supplier || "", kind: entry?.kind || "bill", amount: entry ? String(entry.amount) : "", note: entry?.note || "", method: entry?.method || "", paid: "",
    lines: entry?.lines?.length ? entry.lines.map((l) => ({ item: l.item, qty: String(l.qty), unit: l.unit || "", rate: String(l.rate) })) : [{ ...BLANK }],
  });
  const [f, setF] = useState(init);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const bill = f.kind === "bill";
  const used = bill ? f.lines.filter(filled) : [];
  const total = used.length ? used.reduce((s, l) => s + lineAmount(l), 0) : Number(f.amount) || 0;
  const setLine = (i, k, v) => setF((s) => ({ ...s, lines: s.lines.map((l, j) => (j === i ? { ...l, [k]: v } : l)) }));
  async function submit(e) {
    e.preventDefault(); setErr("");
    if (used.some((l) => !l.item.trim())) return setErr(t("sup.itemNeeded"));
    const paid = Number(f.paid) || 0;
    if (paid > total) return setErr(t("sup.paidTooMuch"));
    const lines = used.map((l) => ({ item: l.item.trim(), qty: Number(l.qty) || 0, unit: l.unit.trim(), rate: Number(l.rate) || 0 }));
    setBusy(true);
    try {
      if (editing) {
        await api.patch(`/suppliers/entry/${entry.id}`, { supplier: f.supplier.trim(), kind: f.kind, note: f.note, method: f.method, ...(lines.length ? { lines } : bill ? { lines: [], amount: total } : { amount: total }) });
        toast.show(t("sup.updated"));
      } else {
        await api.post("/suppliers/entry", { supplier: f.supplier.trim(), kind: f.kind, note: f.note, method: f.method, lines, amount: lines.length ? 0 : total, paid_now: bill ? paid : 0 });
        toast.show(t("suppliers.saved"));
      }
      onDone(f.supplier.trim());
    } catch (x) { setErr(x.message); } finally { setBusy(false); }
  }
  return (
    <Sheet open={open} onClose={onClose} title={editing ? t("sup.editTitle") : t("suppliers.addEntry")}>
      <form className="stack" onSubmit={submit}>
        <Segmented label={t("suppliers.kind")} value={f.kind} onChange={(k) => setF({ ...f, kind: k })} options={[{ value: "bill", label: t("suppliers.bill") }, { value: "payment", label: t("suppliers.payment") }]} />
        <Field label={t("suppliers.name")}>{(p) => <Input {...p} value={f.supplier} onChange={(e) => setF({ ...f, supplier: e.target.value })} readOnly={!!supplier && !editing} autoFocus={!supplier} />}</Field>
        {bill && <div className="stack" style={{ gap: 10 }}>
          <b>{t("sup.goods")}</b>
          {f.lines.map((l, i) => (
            <div key={i} className="stack" style={{ gap: 6, padding: 10, border: "1px solid var(--border)", borderRadius: 12 }}>
              <Input aria-label={`${t("sup.item")} ${i + 1}`} placeholder={t("sup.item")} value={l.item} onChange={(e) => setLine(i, "item", e.target.value)} />
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 6 }}>
                <Input aria-label={`${t("sup.qty")} ${i + 1}`} placeholder={t("sup.qty")} inputMode="decimal" value={l.qty} onChange={(e) => setLine(i, "qty", e.target.value.replace(/[^\d.]/g, ""))} />
                <Input aria-label={`${t("sup.unit")} ${i + 1}`} placeholder={t("sup.unit")} value={l.unit} onChange={(e) => setLine(i, "unit", e.target.value)} maxLength={12} />
                <Input aria-label={`${t("sup.rate")} ${i + 1}`} placeholder={t("sup.rate")} inputMode="decimal" value={l.rate} onChange={(e) => setLine(i, "rate", e.target.value.replace(/[^\d.]/g, ""))} />
              </div>
              <div className="row between"><span className="muted">{t("sup.lineTotal")}: <b dir="ltr">{rs(lineAmount(l))}</b></span>
                {f.lines.length > 1 && <Button type="button" size="sm" variant="ghost" icon="trash" onClick={() => setF((s) => ({ ...s, lines: s.lines.filter((_, j) => j !== i) }))}>{t("sup.removeLine")}</Button>}</div>
            </div>))}
          <Button type="button" size="sm" variant="secondary" icon="plus" onClick={() => setF((s) => ({ ...s, lines: [...s.lines, { ...BLANK }] }))}>{t("sup.addLine")}</Button>
        </div>}
        {(!bill || !used.length) && <Field label={bill ? t("sup.orAmount") : t("suppliers.amount")}>{(p) => <Input {...p} inputMode="numeric" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value.replace(/\D/g, "") })} />}</Field>}
        <div className="row between" style={{ fontSize: 17 }}><span>{t("sup.billTotal")}</span><b dir="ltr">{rs(total)}</b></div>
        {bill && !editing && <Field label={t("sup.paidNow")}>{(p) => <Input {...p} inputMode="numeric" value={f.paid} onChange={(e) => setF({ ...f, paid: e.target.value.replace(/\D/g, "") })} />}</Field>}
        {(!bill || (!editing && Number(f.paid) > 0) || (editing && f.method)) ? <Field label={t("sup.method")}>{(p) => <select {...p} className="input" value={f.method} onChange={(e) => setF({ ...f, method: e.target.value })}>{METHODS.map((m) => <option key={m} value={m}>{t(`sup.m.${m}`)}</option>)}</select>}</Field> : null}
        <Field label={`${t("suppliers.note")} (${t("common.optional")})`} error={err}>{(p) => <Input {...p} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} />}</Field>
        <Button type="submit" loading={busy} disabled={!f.supplier.trim() || total <= 0}>{t("common.save")}</Button>
      </form>
    </Sheet>
  );
}

function List() {
  const t = useT();
  const nav = useNavigate();
  const { data, error, reload } = useApi("/suppliers");
  const [add, setAdd] = useState(false);
  const [q, setQ] = useState("");
  const rows = useMemo(() => (data || []).filter((s) => s.supplier.toLowerCase().includes(q.toLowerCase())), [data, q]);
  const owed = (data || []).reduce((s, x) => s + Math.max(0, x.owed), 0);
  return (
    <div className="page">
      <PageHeader title={t("suppliers.title")} subtitle={t("suppliers.sub")} actions={<Button icon="plus" onClick={() => setAdd(true)}>{t("suppliers.addEntry")}</Button>} />
      <div className="summary"><Card><Stat label={t("suppliers.totalOwed")} value={rs(owed)} /></Card><Card><Stat label={t("suppliers.count")} value={(data || []).length} /></Card></div>
      <div className="filters"><Input type="search" placeholder={t("common.search")} aria-label={t("common.search")} value={q} onChange={(e) => setQ(e.target.value)} /></div>
      {error && !data ? <ErrorState error={error} onRetry={reload} />
        : !data ? <div className="list-grid">{[1, 2, 3].map((i) => <Skeleton key={i} h={72} style={{ borderRadius: 18 }} />)}</div>
        : rows.length === 0 ? <EmptyState icon="truck" title={t("suppliers.empty")} action={<Button size="sm" onClick={() => setAdd(true)}>{t("suppliers.addEntry")}</Button>} />
        : <div className="list-grid">{rows.map((s) => (
          <button key={s.supplier} className="list-item" onClick={() => nav(`/suppliers/${encodeURIComponent(s.supplier)}`)}>
            <Avatar name={s.supplier} size={44} />
            <span className="grow"><b>{s.supplier}</b><small className="muted">{t("suppliers.billed")} {rs(s.billed)} · {t("suppliers.paid")} {rs(s.paid)}</small></span>
            <span className={`amt ${s.owed > 0 ? "pos" : "neg"}`}>{rs(s.owed)}</span>
          </button>))}</div>}
      {add && <EntrySheet open onClose={() => setAdd(false)} onDone={(n) => { setAdd(false); reload(); nav(`/suppliers/${encodeURIComponent(n)}`); }} />}
    </div>
  );
}

function Detail() {
  const name = decodeURIComponent(useParams().name);
  const t = useT();
  const toast = useToast();
  const nav = useNavigate();
  const hist = useApi(`/suppliers/${encodeURIComponent(name)}/history`);
  const list = useApi("/suppliers");
  const [add, setAdd] = useState(false);
  const [edit, setEdit] = useState(null);
  const [ren, setRen] = useState(null);
  const bal = (list.data || []).find((s) => s.supplier === name);
  const refresh = () => { hist.reload(); list.reload(); };
  async function remove(h) {
    if (!window.confirm(t("sup.confirmDelete"))) return;
    try { await api.delete(`/suppliers/entry/${h.id}`); toast.show(t("sup.deleted")); refresh(); } catch (e) { toast.error(e.message); }
  }
  async function rename(e) {
    e.preventDefault();
    try { await api.patch(`/suppliers/${encodeURIComponent(name)}`, { new_name: ren.trim() }); toast.show(t("sup.renamed")); setRen(null); nav(`/suppliers/${encodeURIComponent(ren.trim())}`, { replace: true }); } catch (x) { toast.error(x.message); }
  }
  return (
    <div className="page">
      <div><Link to="/suppliers" className="back"><Icon name="chevL" size={18} />{t("suppliers.title")}</Link></div>
      <PageHeader title={name} subtitle={bal ? `${t("suppliers.owed")}: ${rs(bal.owed)}` : undefined} actions={<><Button variant="secondary" icon="edit" onClick={() => setRen(name)}>{t("sup.rename")}</Button><Button icon="plus" onClick={() => setAdd(true)}>{t("suppliers.addEntry")}</Button></>} />
      {hist.error && !hist.data ? <ErrorState error={hist.error} onRetry={hist.reload} />
        : !hist.data ? <Skeleton h={200} />
        : hist.data.length === 0 ? <EmptyState icon="truck" title={t("suppliers.noHistory")} />
        : <Card style={{ padding: 0 }}><div className="scroll-x"><table className="table" style={{ width: "100%" }}>
          <thead><tr><th>{t("suppliers.date")}</th><th>{t("suppliers.kind")}</th><th>{t("suppliers.note")}</th><th className="r">{t("suppliers.amount")}</th><th /></tr></thead>
          <tbody>{hist.data.map((h) => <tr key={h.id}><td>{dayLabel(h.created_at)}</td><td><Badge tone={h.kind === "bill" ? "warn" : ""}>{t(`suppliers.${h.kind}`)}</Badge>{h.method ? <div className="muted" style={{ fontSize: 12 }}>{t(`sup.m.${h.method}`)}</div> : null}</td>
            <td className="muted">{h.note}{h.lines?.length ? <div style={{ fontSize: 13 }}>{h.lines.map((l) => `${l.item} ${l.qty}${l.unit ? " " + l.unit : ""} x ${l.rate}`).join(", ")}</div> : null}</td>
            <td className="r">{rs(h.amount)}</td>
            <td className="r" style={{ whiteSpace: "nowrap" }}><Button size="sm" variant="ghost" icon="edit" aria-label={t("sup.edit")} onClick={() => setEdit(h)} /><Button size="sm" variant="ghost" icon="trash" aria-label={t("sup.delete")} onClick={() => remove(h)} /></td></tr>)}</tbody>
        </table></div></Card>}
      {add && <EntrySheet open supplier={name} onClose={() => setAdd(false)} onDone={() => { setAdd(false); refresh(); }} />}
      {edit && <EntrySheet open entry={{ ...edit, supplier: name }} onClose={() => setEdit(null)} onDone={(n) => { setEdit(null); if (n && n !== name) nav(`/suppliers/${encodeURIComponent(n)}`, { replace: true }); else refresh(); }} />}
      <Sheet open={ren !== null} onClose={() => setRen(null)} title={t("sup.rename")}>
        <form className="stack" onSubmit={rename}><Field label={t("suppliers.name")}>{(p) => <Input {...p} value={ren || ""} onChange={(e) => setRen(e.target.value)} autoFocus />}</Field><Button type="submit" disabled={!ren?.trim()}>{t("common.save")}</Button></form>
      </Sheet>
    </div>
  );
}

export default function Suppliers() {
  return <Routes><Route index element={<List />} /><Route path=":name" element={<Detail />} /></Routes>;
}
