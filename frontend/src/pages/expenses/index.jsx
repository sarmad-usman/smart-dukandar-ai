import { useMemo, useState } from "react";
import { Badge, Button, Card, EmptyState, ErrorState, Field, Input, PageHeader, Segmented, Sheet, Skeleton, Stat, Toggle, useToast } from "../../ui";
import { useT } from "../../i18n";
import { api } from "../../lib/api";
import { useApi } from "../../lib/useApi";
import { rs, today } from "../../lib/format";
import "./expenses.css";

const CATS = ["rent", "electricity", "wages", "tea", "transport", "other"];
const int = (v) => { const n = Number(String(v).replace(/,/g, "")); return Number.isFinite(n) ? Math.round(n) : NaN; };

function useExpenses() {
  const x = useApi("/expenses?limit=200");
  const data = x.data ? x.data.map((r) => ({ id: r.id, at: r.created_at, category: r.category, amount: r.amount, note: r.note, monthly: !!r.recurring })) : null;
  return { data, error: x.error, loading: x.loading, reload: x.reload };
}

function EditExpense({ item, onClose, onDone }) {
  const t = useT();
  const toast = useToast();
  const [f, setF] = useState({ category: item.category, amount: String(item.amount), note: item.note || "", monthly: !!item.monthly });
  const [busy, setBusy] = useState(false);
  const cats = CATS.includes(f.category) ? CATS : [...CATS, f.category];
  async function save(e) {
    e.preventDefault();
    const a = int(f.amount);
    if (!(a > 0)) return toast.error(t("expenses.badAmount"));
    setBusy(true);
    try { await api.patch(`/expenses/${item.id}`, { category: f.category, amount: a, note: f.note.trim(), monthly: f.monthly }); toast.show(t("exp2.updated")); onDone(); } catch (x) { toast.error(x.message); } finally { setBusy(false); }
  }
  return (
    <Sheet open onClose={onClose} title={t("exp2.editTitle")}>
      <form className="stack" onSubmit={save}>
        <Field label={t("expenses.category")}>{(x) => <select {...x} className="input" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>{cats.map((c) => <option key={c} value={c}>{CATS.includes(c) ? t(`expenses.cat.${c}`) : c}</option>)}</select>}</Field>
        <Field label={t("expenses.amount")}>{(x) => <Input {...x} inputMode="numeric" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} autoFocus />}</Field>
        <Field label={`${t("expenses.note")} (${t("common.optional")})`}>{(x) => <Input {...x} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} />}</Field>
        <label className="row" style={{ gap: 8 }}><input type="checkbox" checked={f.monthly} onChange={(e) => setF({ ...f, monthly: e.target.checked })} /> <span>{t("exp.monthly")}</span></label>
        <Button type="submit" loading={busy}>{t("common.save")}</Button>
      </form>
    </Sheet>
  );
}

function DueCard({ due, onChange }) {
  const t = useT();
  const toast = useToast();
  const [amts, setAmts] = useState({});
  const [busy, setBusy] = useState(null);
  if (!due.length) return null;
  async function act(it, kind) {
    setBusy(it.id + kind);
    try {
      if (kind === "confirm") {
        const a = it.needs_amount ? int(amts[it.id]) : (amts[it.id] ? int(amts[it.id]) : it.suggested_amount);
        if (!(a > 0)) throw new Error(t("expenses.badAmount"));
        await api.post(`/recurring/${it.id}/confirm`, { amount: a });
        toast.show(t("expenses.logged"));
      } else { await api.post(`/recurring/${it.id}/${kind}`); toast.show(t(`expenses.${kind}Done`)); }
      onChange();
    } catch (e) { toast.error(e.message); } finally { setBusy(null); }
  }
  return (
    <Card className="due-card" title={t("expenses.dueTitle")}>
      {due.map((it) => (
        <div className="due-item" key={it.id}>
          <div><b>{it.label}</b><div className="muted" style={{ fontSize: 13 }}>{t(`expenses.cat.${it.category}`)} · {t("expenses.dayN", { n: it.due_day })}{it.overdue_days > 0 ? ` · ${t("expenses.overdue", { n: it.overdue_days })}` : ""}</div></div>
          <div className="actions">
            <Input inputMode="numeric" aria-label={t("expenses.amount")} placeholder={it.suggested_amount ? String(it.suggested_amount) : t("expenses.amount")} value={amts[it.id] ?? ""} onChange={(e) => setAmts({ ...amts, [it.id]: e.target.value })} />
            <Button size="sm" loading={busy === it.id + "confirm"} onClick={() => act(it, "confirm")}>{t("expenses.paid")}</Button>
            <Button size="sm" variant="secondary" loading={busy === it.id + "snooze"} onClick={() => act(it, "snooze")}>{t("expenses.later")}</Button>
            <Button size="sm" variant="ghost" loading={busy === it.id + "skip"} onClick={() => act(it, "skip")}>{t("expenses.skip")}</Button>
          </div>
        </div>
      ))}
    </Card>
  );
}

function RecSheet({ item, onClose, onDone }) {
  const t = useT();
  const toast = useToast();
  const isNew = !item.id;
  const [f, setF] = useState({ category: item.category || "electricity", label: item.label || "", day: String(item.day_of_month || 1), mode: item.amount_mode || "ask", amount: item.fixed_amount ? String(item.fixed_amount) : "", active: item.active !== 0 });
  const [busy, setBusy] = useState(false);
  const day = int(f.day);
  const okDay = day >= 1 && day <= 31;
  const okAmt = f.mode === "ask" || int(f.amount) > 0;
  async function save(e) {
    e.preventDefault();
    if (!okDay || !okAmt || (isNew && f.label.trim().length < 2)) return;
    setBusy(true);
    try {
      const fixed = f.mode === "fixed" ? int(f.amount) : undefined;
      if (isNew) await api.post("/recurring", { category: f.category, label: f.label.trim(), day_of_month: day, amount_mode: f.mode, fixed_amount: fixed ?? null });
      else await api.patch(`/recurring/${item.id}`, { day_of_month: day, amount_mode: f.mode, fixed_amount: fixed, active: f.active });
      toast.show(t("expenses.saved")); onDone();
    } catch (x) { toast.error(x.message); } finally { setBusy(false); }
  }
  return (
    <Sheet open onClose={onClose} title={isNew ? t("expenses.addBill") : item.label}>
      <form className="stack" onSubmit={save}>
        {isNew && <>
          <Field label={t("expenses.label")}>{(x) => <Input {...x} value={f.label} onChange={(e) => setF({ ...f, label: e.target.value })} autoFocus />}</Field>
          <Field label={t("expenses.category")}>{(x) => <select {...x} className="input" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>{CATS.map((c) => <option key={c} value={c}>{t(`expenses.cat.${c}`)}</option>)}</select>}</Field>
        </>}
        <Field label={t("expenses.dayOfMonth")} hint={t("expenses.dayHint")} error={f.day !== "" && !okDay ? t("expenses.badDay") : undefined}>{(x) => <Input {...x} inputMode="numeric" value={f.day} onChange={(e) => setF({ ...f, day: e.target.value })} />}</Field>
        <Field label={t("expenses.amountMode")}>{() => <Segmented value={f.mode} onChange={(m) => setF({ ...f, mode: m })} label={t("expenses.amountMode")} options={[{ value: "ask", label: t("expenses.askEachTime") }, { value: "fixed", label: t("expenses.fixed") }]} />}</Field>
        {f.mode === "fixed" && <Field label={t("expenses.amount")}>{(x) => <Input {...x} inputMode="numeric" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} />}</Field>}
        {!isNew && <label className="row" style={{ gap: 12 }}><Toggle checked={f.active} onChange={(v) => setF({ ...f, active: v })} label={t("expenses.active")} /><span>{t("expenses.active")}</span></label>}
        <Button type="submit" loading={busy} disabled={!okDay || !okAmt}>{t("common.save")}</Button>
      </form>
    </Sheet>
  );
}

export default function Expenses() {
  const t = useT();
  const toast = useToast();
  const exp = useExpenses();
  const buys = useApi("/expenses/purchases");
  const rec = useApi("/recurring");
  const due = useApi("/recurring/due");
  const [tab, setTab] = useState("expenses");
  const [cat, setCat] = useState("tea");
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [edit, setEdit] = useState(null);
  const [editExp, setEditExp] = useState(null);
  const [monthly, setMonthly] = useState(false);

  const list = exp.data || [];
  const todayTotal = useMemo(() => list.filter((e) => !e.monthly && e.at.startsWith(today())).reduce((s, e) => s + e.amount, 0), [list]);
  const monthTotal = useMemo(() => list.filter((e) => e.at.startsWith(today().slice(0, 7))).reduce((s, e) => s + e.amount, 0), [list]);
  const bought = buys.data || [];
  const boughtToday = bought.filter((b) => b.created_at.startsWith(today())).reduce((a, b) => a + b.amount, 0);
  const boughtMonth = bought.filter((b) => b.created_at.startsWith(today().slice(0, 7))).reduce((a, b) => a + b.amount, 0);
  const refreshAll = () => { buys.reload(); exp.reload(); rec.reload(); due.reload(); };

  async function log(e) {
    e.preventDefault();
    const a = int(amount);
    if (!(a > 0)) return toast.error(t("expenses.badAmount"));
    setBusy(true);
    try { await api.tool("log_expense", { category: cat, amount: a, note: note.trim(), monthly }); toast.show(t("expenses.logged")); setAmount(""); setNote(""); setMonthly(false); exp.reload(); } catch (x) { toast.error(x.message); } finally { setBusy(false); }
  }

  return (
    <div className="page">
      <PageHeader title={t("expenses.title")} subtitle={t("expenses.sub")} />
      <DueCard due={Array.isArray(due.data) ? due.data : []} onChange={refreshAll} />
      <div className="grid cols-2">
        <Card><Stat label={t("expenses.today")} value={rs(todayTotal)} /></Card>
        <Card><Stat label={t("expenses.thisMonth")} value={rs(monthTotal)} /></Card>
      </div>
      <Segmented value={tab} onChange={setTab} label={t("expenses.title")} options={[{ value: "expenses", label: t("expenses.tabExpenses") }, { value: "recurring", label: t("expenses.tabRecurring") }]} />

      {tab === "expenses" && <>
        <Card title={t("expenses.add")}>
          <form className="stack" onSubmit={log}>
            <div className="cats" role="group" aria-label={t("expenses.category")}>{CATS.map((c) => <button type="button" className="cat" key={c} aria-pressed={cat === c} onClick={() => setCat(c)}>{t(`expenses.cat.${c}`)}</button>)}</div>
            <div className="exp-grid">
              <Field label={t("expenses.amount")}>{(x) => <Input {...x} inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="500" />}</Field>
              <Field label={`${t("expenses.note")} (${t("common.optional")})`}>{(x) => <Input {...x} value={note} onChange={(e) => setNote(e.target.value)} />}</Field>
            </div>
            <label className="row" style={{ gap: 8 }}><input type="checkbox" checked={monthly} onChange={(e) => setMonthly(e.target.checked)} /> <span>{t("exp.monthly")}</span></label>
            <div><Button type="submit" icon="plus" loading={busy} disabled={amount === ""}>{t("expenses.logIt")}</Button></div>
          </form>
        </Card>
        <Card title={t("expenses.recent")}>
          {exp.loading && !exp.data ? <Skeleton h={120} /> : exp.error && !exp.data ? <ErrorState error={exp.error} onRetry={exp.reload} /> : !list.length ? <EmptyState icon="dollar" title={t("expenses.empty")} /> :
            list.slice(0, 30).map((e, i) => (
              <div className="exp-row" key={e.id ?? e.at + i}><div><Badge tone="neutral">{CATS.includes(e.category) ? t(`expenses.cat.${e.category}`) : e.category}</Badge> {e.monthly && <Badge tone="warn">{t("exp.monthlyBadge")}</Badge>} <span className="muted" style={{ fontSize: 13 }}>{e.at.slice(0, 16).replace("T", " ")}</span>{e.note && <div style={{ fontSize: 14 }}>{e.note}</div>}</div>
                <div className="row" style={{ gap: 4 }}><b>{rs(e.amount)}</b>
                  <Button size="sm" variant="ghost" icon="edit" aria-label={t("exp2.edit")} onClick={() => setEditExp(e)} />
                  <Button size="sm" variant="ghost" icon="trash" aria-label={t("exp2.delete")} onClick={async () => { if (!window.confirm(t("exp2.confirmDelete"))) return; try { await api.delete(`/expenses/${e.id}`); toast.show(t("exp2.deleted")); exp.reload(); } catch (x) { toast.error(x.message); } }} /></div></div>
            ))}
        </Card>
        <Card title={t("expenses.goods.title")}>
          <p className="muted" style={{ marginBottom: 8 }}>{t("expenses.goods.hint")}</p>
          <div className="grid cols-2" style={{ marginBottom: 8 }}>
            <Stat label={t("expenses.goods.today")} value={rs(boughtToday)} />
            <Stat label={t("expenses.goods.month")} value={rs(boughtMonth)} />
          </div>
          {buys.loading && !buys.data ? <Skeleton h={80} /> : !bought.length ? <EmptyState icon="dollar" title={t("expenses.goods.empty")} /> :
            bought.slice(0, 30).map((b) => (
              <div className="exp-row" key={b.id}>
                <div><b>{b.what || "-"}</b>{b.supplier && <> <Badge tone="neutral">{b.supplier}</Badge></>}<div className="muted" style={{ fontSize: 13 }}>{b.created_at.slice(0, 16).replace("T", " ")}</div></div>
                <b>{rs(b.amount)}</b>
              </div>
            ))}
        </Card>
      </>}

      {tab === "recurring" && (
        <Card title={t("expenses.tabRecurring")} action={<Button size="sm" icon="plus" onClick={() => setEdit({})}>{t("expenses.addBill")}</Button>}>
          <p className="muted" style={{ marginBottom: 8 }}>{t("expenses.recurringHint")}</p>
          {rec.loading && !rec.data ? <Skeleton h={120} /> : rec.error && !rec.data ? <ErrorState error={rec.error} onRetry={rec.reload} /> : !(rec.data || []).length ? <EmptyState icon="refresh" title={t("expenses.noRecurring")} /> :
            rec.data.map((r) => (
              <div className="rec-row" key={r.id}>
                <div><b>{r.label}</b> {!r.active && <Badge tone="neutral">{t("expenses.paused")}</Badge>}<div className="muted" style={{ fontSize: 13 }}>{t(`expenses.cat.${r.category}`)} · {t("expenses.dayN", { n: r.day_of_month })} · {r.amount_mode === "fixed" ? rs(r.fixed_amount) : t("expenses.askEachTime")}</div></div>
                <Button size="sm" variant="secondary" icon="edit" onClick={() => setEdit(r)}>{t("common.edit")}</Button>
              </div>
            ))}
        </Card>
      )}
      {editExp && <EditExpense item={editExp} onClose={() => setEditExp(null)} onDone={() => { setEditExp(null); exp.reload(); }} />}
      {edit && <RecSheet item={edit} onClose={() => setEdit(null)} onDone={() => { setEdit(null); refreshAll(); }} />}
    </div>
  );
}
