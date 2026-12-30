import { useState } from "react";
import { Button, Card, Field, Icon, Input, Sheet, Skeleton, useToast } from "../../ui";
import { useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { api } from "../../lib/api";
import { rs } from "../../lib/format";

const int = (v) => { const n = Number(String(v).replace(/,/g, "")); return Number.isFinite(n) ? Math.round(n) : NaN; };

/** Optional record of what the goods on the shelves are worth. Nothing asks for it: the shopkeeper adds it when he likes. */
export default function StockValue() {
  const t = useT();
  const toast = useToast();
  const sv = useApi("/stock-value");
  const [open, setOpen] = useState(false);
  const [val, setVal] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const d = sv.data;

  function show() { setVal(d ? String(d.system.at_cost) : ""); setNote(""); setOpen(true); }
  async function save() {
    const v = int(val);
    if (!(v >= 0)) return toast.error(t("stockvalue.bad"));
    setBusy(true);
    try { await api.post("/stock-value", { value: v, note }); toast.show(t("stockvalue.saved")); setOpen(false); sv.reload(); }
    catch (e) { toast.error(e.message); } finally { setBusy(false); }
  }
  async function remove(id) {
    try { await api.delete(`/stock-value/${id}`); sv.reload(); } catch (e) { toast.error(e.message); }
  }
  return (
    <Card className="sv-card" title={t("stockvalue.title")} action={<Button size="sm" variant="secondary" icon="plus" onClick={show} disabled={!d}>{t("stockvalue.add")}</Button>}>
      {!d ? <Skeleton h={56} /> : (
        <>
          <p className="muted" style={{ margin: "0 0 10px" }}>{t("stockvalue.hint")}</p>
          <div className="sv-row">
            <div><small>{t("stockvalue.system")}</small><b>{rs(d.system.at_cost)}</b></div>
            <div><small>{t("stockvalue.atPrice")}</small><b>{rs(d.system.at_price)}</b></div>
            <div><small>{t("stockvalue.mine")}</small><b>{d.last ? rs(d.last.value) : "-"}</b>{d.last && <em>{d.last.day}</em>}</div>
          </div>
        </>
      )}
      <Sheet open={open} onClose={() => setOpen(false)} title={t("stockvalue.add")}>
        <p className="muted">{t("stockvalue.sheetHint", { v: rs(d?.system.at_cost) })}</p>
        <Field label={t("stockvalue.amount")}>{(x) => <Input {...x} inputMode="numeric" value={val} onChange={(e) => setVal(e.target.value)} autoFocus />}</Field>
        <Field label={`${t("stockvalue.note")} (${t("common.optional")})`}>{(x) => <Input {...x} value={note} onChange={(e) => setNote(e.target.value)} maxLength={200} />}</Field>
        <Button style={{ marginTop: 14 }} loading={busy} onClick={save}>{t("stockvalue.save")}</Button>
        {d?.history?.length > 0 && <>
          <div className="inv-sub" style={{ marginTop: 20 }}>{t("stockvalue.history")}</div>
          <ul className="sv-hist">
            {d.history.map((h) => (
              <li key={h.id}><span>{h.day}</span><b>{rs(h.value)}</b><small>{h.note}</small>
                <button type="button" className="btn btn-ghost btn-sm btn-icon" aria-label={t("common.delete")} onClick={() => remove(h.id)}><Icon name="trash" size={16} /></button></li>
            ))}
          </ul>
        </>}
      </Sheet>
    </Card>
  );
}
