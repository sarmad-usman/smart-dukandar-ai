import { useMemo, useState } from "react";
import { Badge, Button, Card, EmptyState, ErrorState, Field, Input, PageHeader, Segmented, Sheet, Skeleton, Stat, useToast, Icon } from "../../ui";
import { useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { api } from "../../lib/api";
import { rs, num } from "../../lib/format";
import StockValue from "./StockValue";
import "./inventory.css";

const REASONS = ["purchase", "damage", "expired", "count_correction", "other"];
const ADJUST_REASONS = REASONS.filter((r) => r !== "purchase");   // buying goods goes through "Buy more", which also records the money
const int = (v) => { const n = Number(String(v).replace(/,/g, "")); return Number.isFinite(n) ? Math.round(n) : NaN; };

function ItemSheet({ item, onClose, onChanged, suggestion }) {
  const t = useT();
  const toast = useToast();
  const [price, setPrice] = useState(String(item.sale_price));
  const [cost, setCost] = useState(String(item.unit_cost));
  const [level, setLevel] = useState(String(item.reorder_level));
  const [delta, setDelta] = useState("");
  const [sign, setSign] = useState(1);
  const [reason, setReason] = useState("count_correction");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState("");
  const [rs_, setRs] = useState({ qty: "", cost: String(item.unit_cost), pay: "cash", paid: "", supplier: "" });   // re-order form
  const sups = useApi("/suppliers");
  const rQty = Math.round(Number(rs_.qty) || 0), rCost = Math.round(Number(rs_.cost) || 0), rTotal = rQty * rCost;
  async function restock() {
    if (!(rQty > 0) || !(rCost > 0)) return toast.error(t("inventory.badNumber"));
    setBusy("restock");
    try {
      const r = await api.post(`/stock/${item.id}/restock`, { qty: rQty, unit_cost: rCost, pay: rs_.pay, supplier: rs_.supplier.trim(), ...(rs_.pay === "part" ? { paid: Math.round(Number(rs_.paid) || 0) } : {}) });
      toast.show(`${t("inv.restockSaved")}. ${r.owed > 0 ? `${t("inv.restockOwed")}: ${rs(r.owed)}` : r.paid > 0 ? `${t("inv.restockFromBox")}: ${rs(r.paid)}` : ""}`);
      setRs({ ...rs_, qty: "", paid: "" }); moves.reload(); sups.reload(); onChanged();
    } catch (e) { toast.error(e.message); } finally { setBusy(""); }
  }
  const fc = useApi(`/insights/forecast?item=${encodeURIComponent(item.name)}`);
  const moves = useApi(`/stock/moves?item_id=${item.id}`);
  const p = int(price), c = int(cost);
  const below = p > 0 && c > 0 && p < c;

  async function savePrice() {
    if (!(p > 0) || !(c >= 0) || !(int(level) >= 0)) return toast.error(t("inventory.badNumber"));
    setBusy("price");
    try { await api.patch(`/stock/${item.id}/price`, { sale_price: p, unit_cost: c, reorder_level: int(level) }); toast.show(t("inventory.priceSaved")); onChanged(); }
    catch (e) { toast.error(e.message); } finally { setBusy(""); }
  }
  async function adjust() {
    const d = int(delta);
    if (!(d > 0)) return toast.error(t("inventory.badNumber"));
    setBusy("adj");
    try { await api.post(`/stock/${item.id}/adjust`, { delta: sign * d, reason, note }); toast.show(t("inventory.stockSaved")); setDelta(""); setNote(""); moves.reload(); onChanged(); }
    catch (e) { toast.error(e.message); } finally { setBusy(""); }
  }
  return (
    <Sheet open onClose={onClose} title={item.name}>
      <div className="row" style={{ marginBottom: 6 }}>
        <Badge tone={item.low_stock ? "warn" : ""}>{t("inventory.inStock")}: {num(item.stock)}</Badge>
        {item.margin_pct != null && <Badge tone="info">{t("inventory.margin")} {item.margin_pct}%</Badge>}
        {fc.data && <Badge tone="neutral">{t("inventory.forecast7")}: {Math.round(fc.data.expected_7d)}</Badge>}
      </div>
      {suggestion && (
        <div className="card" style={{ padding: 12, margin: "12px 0", background: "var(--primary-soft)" }}>
          <div className="row between"><span><Badge>AI</Badge> {t("inventory.suggested")}: <b>{rs(suggestion.suggested_price)}</b> ({suggestion.change_pct > 0 ? "+" : ""}{suggestion.change_pct}%)</span>
            <Button size="sm" variant="secondary" onClick={() => setPrice(String(suggestion.suggested_price))}>{t("inventory.useSuggestion")}</Button></div>
        </div>
      )}
      <div className="inv-sub">{t("inventory.prices")}</div>
      <div className="inv-grid2">
        <Field label={t("inventory.salePrice")}>{(x) => <Input {...x} inputMode="numeric" value={price} onChange={(e) => setPrice(e.target.value)} />}</Field>
        <Field label={t("inventory.costPrice")}>{(x) => <Input {...x} inputMode="numeric" value={cost} onChange={(e) => setCost(e.target.value)} />}</Field>
        <Field label={t("inventory.reorderLevel")}>{(x) => <Input {...x} inputMode="numeric" value={level} onChange={(e) => setLevel(e.target.value)} />}</Field>
      </div>
      {below && <p className="badge danger" style={{ marginTop: 10, whiteSpace: "normal" }}>{t("inventory.belowCost")}</p>}
      <Button style={{ marginTop: 12 }} loading={busy === "price"} onClick={savePrice}>{t("common.save")}</Button>

      <div className="inv-sub">{t("inv.restock")}</div>
      <div className="inv-grid2">
        <Field label={t("inv.restockQty")}>{(x) => <Input {...x} inputMode="numeric" value={rs_.qty} onChange={(e) => setRs({ ...rs_, qty: e.target.value.replace(/\D/g, "").slice(0, 7) })} />}</Field>
        <Field label={t("inv.restockCost")}>{(x) => <Input {...x} inputMode="numeric" value={rs_.cost} onChange={(e) => setRs({ ...rs_, cost: e.target.value.replace(/\D/g, "").slice(0, 8) })} />}</Field>
      </div>
      <Segmented value={rs_.pay} onChange={(v) => setRs({ ...rs_, pay: v })} label={t("inv.restock")} options={[{ value: "cash", label: t("inv.payCash") }, { value: "credit", label: t("inv.payCredit") }, { value: "part", label: t("inv.payPart") }]} />
      {rs_.pay === "part" && <Field label={t("inv.paidNow")}>{(x) => <Input {...x} inputMode="numeric" value={rs_.paid} onChange={(e) => setRs({ ...rs_, paid: e.target.value.replace(/\D/g, "").slice(0, 9) })} />}</Field>}
      <Field label={rs_.pay === "cash" ? t("inv.supplierOpt") : t("inv.supplier")}>{(x) => <Input {...x} list="inv-suppliers" value={rs_.supplier} onChange={(e) => setRs({ ...rs_, supplier: e.target.value })} />}</Field>
      <datalist id="inv-suppliers">{(sups.data || []).map((s) => <option key={s.supplier} value={s.supplier} />)}</datalist>
      {rTotal > 0 && <div className="row between" style={{ marginTop: 8 }}><span>{t("inv.restockTotal")}</span><b dir="ltr">{rs(rTotal)}</b></div>}
      <Button style={{ marginTop: 12 }} loading={busy === "restock"} disabled={!(rTotal > 0)} onClick={restock}>{t("inv.restockBtn")}</Button>

      <div className="inv-sub">{t("inventory.adjust")}</div>
      <p className="muted" style={{ marginBottom: 8 }}>{t("inv.adjustHint")}</p>
      <Segmented value={sign} onChange={setSign} label={t("inventory.adjust")} options={[{ value: 1, label: `+ ${t("inventory.add")}` }, { value: -1, label: `− ${t("inventory.remove")}` }]} />
      <div className="inv-grid2" style={{ marginTop: 10 }}>
        <Field label={t("inventory.quantity")}>{(x) => <Input {...x} inputMode="numeric" value={delta} onChange={(e) => setDelta(e.target.value)} />}</Field>
        <Field label={t("inventory.reason")}>{(x) => <select {...x} className="input" value={reason} onChange={(e) => setReason(e.target.value)}>{ADJUST_REASONS.map((r) => <option key={r} value={r}>{t(`inventory.reason.${r}`)}</option>)}</select>}</Field>
      </div>
      <Field label={`${t("inventory.note")} (${t("common.optional")})`}>{(x) => <Input {...x} value={note} onChange={(e) => setNote(e.target.value)} />}</Field>
      <Button style={{ marginTop: 12 }} variant="secondary" loading={busy === "adj"} onClick={adjust}>{t("inventory.applyAdjust")}</Button>

      <div className="inv-sub">{t("inventory.history")}</div>
      {moves.loading && <Skeleton h={40} />}
      {moves.data?.length === 0 && <div className="muted">{t("common.noData")}</div>}
      {moves.data?.slice(0, 8).map((m) => (
        <div className="inv-move" key={m.id}><span>{t(`inventory.reason.${m.reason}`)}<br /><small className="muted">{m.created_at.slice(0, 10)} {m.note}</small></span><span className={m.delta > 0 ? "pos" : "neg"}>{m.delta > 0 ? "+" : ""}{m.delta}</span></div>
      ))}
    </Sheet>
  );
}

function AddSheet({ onClose, onDone }) {
  const t = useT();
  const toast = useToast();
  const [f, setF] = useState({ name: "", add_stock: "", unit_cost: "", sale_price: "", aliases: "" });
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const ok = f.name.trim() && int(f.sale_price) > 0 && int(f.unit_cost) >= 0;
  async function save(e) {
    e.preventDefault();
    if (!ok) return;
    setBusy(true);
    const args = { name: f.name.trim(), add_stock: int(f.add_stock) || 0, unit_cost: int(f.unit_cost), sale_price: int(f.sale_price) };
    if (f.aliases.trim()) args.aliases = f.aliases.trim();
    try { await api.tool("update_inventory", args); toast.show(t("inventory.added")); onDone(); } catch (x) { toast.error(x.message); } finally { setBusy(false); }
  }
  return (
    <Sheet open onClose={onClose} title={t("inventory.addItem")}>
      <form className="stack" onSubmit={save}>
        <Field label={t("inventory.name")}>{(x) => <Input {...x} value={f.name} onChange={set("name")} autoFocus />}</Field>
        <div className="inv-grid2">
          <Field label={t("inventory.salePrice")}>{(x) => <Input {...x} inputMode="numeric" value={f.sale_price} onChange={set("sale_price")} />}</Field>
          <Field label={t("inventory.costPrice")}>{(x) => <Input {...x} inputMode="numeric" value={f.unit_cost} onChange={set("unit_cost")} />}</Field>
          <Field label={t("inventory.openingQty")}>{(x) => <Input {...x} inputMode="numeric" value={f.add_stock} onChange={set("add_stock")} />}</Field>
          <Field label={`${t("inventory.aliases")} (${t("common.optional")})`}>{(x) => <Input {...x} value={f.aliases} onChange={set("aliases")} placeholder="chai, tea" />}</Field>
        </div>
        <Button type="submit" loading={busy} disabled={!ok}>{t("common.add")}</Button>
      </form>
    </Sheet>
  );
}

function BulkSheet({ ids, count, onClose, onDone }) {
  const t = useT();
  const toast = useToast();
  const [mode, setMode] = useState("percent");
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const v = Number(value);
  const ok = value !== "" && Number.isFinite(v) && (mode === "percent" ? v >= -90 && v <= 500 && v !== 0 : v > 0);
  async function apply() {
    setBusy(true);
    try {
      const r = await api.post("/stock/bulk-price", { mode, value: v, item_ids: ids.length ? ids : null });
      toast.show(t("inventory.bulkDone", { n: r.changed.length }) + (r.warnings.length ? ` · ${t("inventory.belowCostN", { n: r.warnings.length })}` : ""));
      onDone();
    } catch (e) { toast.error(e.message); } finally { setBusy(false); }
  }
  return (
    <Sheet open onClose={onClose} title={t("inventory.bulkTitle")}>
      <p className="muted" style={{ marginBottom: 12 }}>{ids.length ? t("inventory.bulkSelected", { n: ids.length }) : t("inventory.bulkAll", { n: count })}</p>
      <Segmented value={mode} onChange={setMode} label={t("inventory.bulkTitle")} options={[{ value: "percent", label: t("inventory.byPercent") }, { value: "set", label: t("inventory.sameprice") }]} />
      <div style={{ marginTop: 12 }}>
        <Field label={mode === "percent" ? t("inventory.percentHint") : t("inventory.salePrice")}>{(x) => <Input {...x} inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} autoFocus />}</Field>
      </div>
      <Button style={{ marginTop: 14 }} loading={busy} disabled={!ok} onClick={apply}>{t("inventory.apply")}</Button>
    </Sheet>
  );
}

export default function Inventory() {
  const t = useT();
  const toast = useToast();
  const stock = useApi("/stock");
  const sugg = useApi("/ml/price-suggestions");
  const reorder = useApi("/insights/reorder");
  const [tab, setTab] = useState("stock");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(null);
  const [adding, setAdding] = useState(false);
  const [bulk, setBulk] = useState(false);
  const [sel, setSel] = useState(new Set());
  const [selecting, setSelecting] = useState(false);

  const items = stock.data?.items || [];
  const shown = useMemo(() => items.filter((i) => `${i.name} ${i.aliases || ""}`.toLowerCase().includes(q.trim().toLowerCase())), [items, q]);
  const suggMap = useMemo(() => Object.fromEntries((Array.isArray(sugg.data) ? sugg.data : []).map((s) => [s.item, s])), [sugg.data]);
  const low = items.filter((i) => i.low_stock);
  const refresh = () => { stock.reload(); reorder.reload(); sugg.reload(); };
  const toggle = (id) => setSel((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });

  if (stock.error && !stock.data) return <ErrorState error={stock.error} onRetry={stock.reload} />;
  const totals = stock.data?.totals;
  const openItem = items.find((i) => i.id === open);

  return (
    <div className="page">
      <PageHeader title={t("inventory.title")} subtitle={t("inventory.sub")} actions={<>
        <Button variant="secondary" icon="edit" onClick={() => setBulk(true)} disabled={!items.length}>{t("inventory.bulkTitle")}</Button>
        <Button icon="plus" onClick={() => setAdding(true)}>{t("inventory.addItem")}</Button>
      </>} />
      <div className="inv-stats">
        {!totals ? [0, 1, 2, 3].map((i) => <Skeleton key={i} h={78} />) : <>
          <Card><Stat label={t("inventory.items")} value={num(totals.items)} /></Card>
          <Card><Stat label={t("inventory.units")} value={num(totals.units)} /></Card>
          <Card><Stat label={t("inventory.valueCost")} value={rs(totals.value_at_cost)} /></Card>
          <Card><Stat label={t("inventory.expectedProfit")} value={rs(totals.expected_profit)} /></Card>
          <Card><Stat label={t("inventory.restock")} value={num(totals.low_stock)} tone={totals.low_stock ? "bad" : undefined} /></Card>
        </>}
      </div>
      <StockValue />
      <Segmented value={tab} onChange={setTab} label={t("inventory.title")} options={[{ value: "stock", label: t("inventory.tabStock") }, { value: "restock", label: `${t("inventory.restock")} (${low.length})` }, { value: "history", label: t("inventory.history") }]} />

      {tab === "stock" && <>
        <div className="inv-tools">
          <Input type="search" placeholder={t("common.search")} aria-label={t("common.search")} value={q} onChange={(e) => setQ(e.target.value)} />
          <Button variant={selecting ? "primary" : "secondary"} size="sm" icon="check" onClick={() => { setSelecting(!selecting); setSel(new Set()); }}>{t("inventory.select")}</Button>
          {selecting && <Button size="sm" variant="ghost" onClick={() => setSel(new Set(shown.map((i) => i.id)))}>{t("inventory.selectAll")}</Button>}
          {selecting && sel.size > 0 && <Button size="sm" onClick={() => setBulk(true)}>{t("inventory.bulkSelected", { n: sel.size })}</Button>}
        </div>
        {stock.loading && !stock.data ? <div className="inv-list">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} h={64} />)}</div>
          : !shown.length ? <EmptyState icon="box" title={t("inventory.empty")} action={<Button icon="plus" onClick={() => setAdding(true)}>{t("inventory.addItem")}</Button>} />
          : <div className="inv-list">{shown.map((i, n) => (
            <button key={i.id} className="inv-row" style={{ animationDelay: `${Math.min(n, 12) * 25}ms` }} onClick={() => (selecting ? toggle(i.id) : setOpen(i.id))}>
              {selecting ? <input type="checkbox" className="inv-check" checked={sel.has(i.id)} readOnly aria-label={i.name} /> : <div className="inv-qty" style={{ color: i.low_stock ? "var(--warn)" : undefined }}>{num(i.stock)}</div>}
              <div style={{ minWidth: 0 }}><div className="name">{i.name}</div><div className="meta"><span>{t("inventory.costPrice")} {rs(i.unit_cost)}</span>{i.margin_pct != null && <span>{i.margin_pct}%</span>}</div></div>
              <div className="right"><span className="price">{rs(i.sale_price)}</span>{i.below_cost ? <Badge tone="danger">{t("inventory.belowCostShort")}</Badge> : i.low_stock ? <Badge tone="warn">{t("inventory.low")}</Badge> : suggMap[i.name] ? <Badge tone="info">AI {suggMap[i.name].change_pct > 0 ? "+" : ""}{suggMap[i.name].change_pct}%</Badge> : null}</div>
            </button>))}</div>}
      </>}

      {tab === "restock" && (
        <div className="stack">
          <Card title={t("inventory.restockList")}>
            {!low.length ? <div className="muted">{t("inventory.noLow")}</div> : low.map((i) => (
              <div key={i.id} className="inv-kv"><span><b>{i.name}</b><br /><small className="muted">{t("inventory.inStock")}: {i.stock} · {t("inventory.reorderLevel")}: {i.reorder_level}</small></span><Button size="sm" variant="secondary" onClick={() => setOpen(i.id)}>{t("inventory.addStock")}</Button></div>
            ))}
          </Card>
          <Card title={<span><Badge>AI</Badge> {t("inventory.reorderAI")}</span>}>
            {reorder.loading && !reorder.data ? <Skeleton h={60} /> : !(reorder.data || []).filter((r) => r.suggested_qty > 0).length ? <div className="muted">{t("inventory.noReorder")}</div> :
              reorder.data.filter((r) => r.suggested_qty > 0).map((r) => {
                const it = items.find((x) => x.name === r.item);
                return <div key={r.item} className="inv-kv"><span><b>{r.item}</b><br /><small className="muted">{t("inventory.daysLeft", { n: r.days_left ?? "—" })} · {t("inventory.forecast7")} {Math.round(r.expected_7d)} · ~{rs(r.est_cost)}</small></span><Badge tone="warn">+{r.suggested_qty}</Badge>{it && <Button size="sm" variant="secondary" onClick={() => setOpen(it.id)}>{t("inventory.addStock")}</Button>}</div>;
              })}
          </Card>
        </div>
      )}
      {tab === "history" && <History />}

      {openItem && <ItemSheet item={openItem} suggestion={suggMap[openItem.name]} onClose={() => setOpen(null)} onChanged={refresh} />}
      {adding && <AddSheet onClose={() => setAdding(false)} onDone={() => { setAdding(false); refresh(); }} />}
      {bulk && <BulkSheet ids={[...sel]} count={items.length} onClose={() => setBulk(false)} onDone={() => { setBulk(false); setSel(new Set()); setSelecting(false); refresh(); }} />}
    </div>
  );
}

function History() {
  const t = useT();
  const m = useApi("/stock/moves");
  if (m.error) return <ErrorState error={m.error} onRetry={m.reload} />;
  if (!m.data) return <Skeleton h={200} />;
  if (!m.data.length) return <EmptyState icon="file" title={t("common.noData")} />;
  return <Card>{m.data.map((x) => <div className="inv-move" key={x.id}><span><b>{x.item}</b><br /><small className="muted">{x.created_at.slice(0, 16).replace("T", " ")} · {t(`inventory.reason.${x.reason}`)} {x.note}</small></span><span className={x.delta > 0 ? "pos" : "neg"}>{x.delta > 0 ? "+" : ""}{x.delta} <small className="muted">→ {x.stock_after}</small></span></div>)}</Card>;
}
