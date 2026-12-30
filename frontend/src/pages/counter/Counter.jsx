import VoicePanel from "./VoicePanel";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Badge, Button, Card, EmptyState, Field, Icon, Input, PageHeader, Segmented, Sheet, Skeleton, useToast } from "../../ui";
import { useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { api, newKey } from "../../lib/api";
import { rs } from "../../lib/format";
import { useMe } from "../../lib/me";
import "./counter.css";

const HIGH = 5000;

function buildArgs(cart, kind, customer, paid, extra = {}) {
  const args = {
    kind,
    items: cart.map((l) => ({ name: l.name, qty: Number(l.qty), ...(l.unit_price ? { unit_price: Number(l.unit_price) } : {}) })),
    ...extra,
  };
  if (customer) args.customer_id = customer;
  if (kind === "credit" && paid !== "" && paid != null) args.paid = Number(paid);
  return args;
}

export default function Counter() {
  const t = useT();
  const toast = useToast();
  const nav = useNavigate();
  const me = useMe();
  const inv = useApi("/inventory");
  const cust = useApi("/customers");

  const [cart, setCart] = useState([]);
  const [kind, setKind] = useState("cash");
  const [customer, setCustomer] = useState("");
  const [paid, setPaid] = useState("");
  const [picker, setPicker] = useState(false);
  const [q, setQ] = useState("");
  const [error, setError] = useState("");
  const [limitHit, setLimitHit] = useState(false);
  const [stream, setStream] = useState(null);
  const [voice, setVoice] = useState({ state: "idle", heard: "", msg: "", tone: "" });
  const [typed, setTyped] = useState("");
  const [preview, setPreview] = useState(null);
  const [allowOver, setAllowOver] = useState(false);
  const [recv, setRecv] = useState("");              // old credit paid back on its own, without buying anything
  const [recvBusy, setRecvBusy] = useState(false);
  const [oldPaid, setOldPaid] = useState("");        // old credit the customer pays back together with this sale
  const [busy, setBusy] = useState(false);
  const rec = useRef(null);

  const items = inv.data || [];
  const byName = useMemo(() => Object.fromEntries(items.map((i) => [i.name.toLowerCase(), i])), [items]);
  const customers = cust.data || [];
  const sel = customers.find((c) => c.code === customer);
  const total = cart.reduce((s, l) => s + (Number(l.unit_price) || l.sale_price || 0) * (Number(l.qty) || 0), 0);
  const paidNum = kind === "cash" ? total : Math.min(total, Number(paid) || 0);

  const patch = (i, p) => setCart((c) => c.map((l, k) => (k === i ? { ...l, ...p } : l)));
  const addItem = (it) => {
    setCart((c) => {
      const i = c.findIndex((l) => l.name === it.name);
      if (i >= 0) return c.map((l, k) => (k === i ? { ...l, qty: Number(l.qty) + 1 } : l));
      return [...c, { name: it.name, qty: 1, unit_price: "", sale_price: it.sale_price, stock: it.stock }];
    });
    setPicker(false); setQ("");
  };
  const clear = () => { setCart([]); setPaid(""); setCustomer(""); setKind("cash"); setError(""); setAllowOver(false); };

  function applyProposal(res) {
    const p = res.proposal;
    if (p.status !== "ok") {
      const miss = (p.unmatched || []).join(", ");
      setVoice((v) => ({ ...v, msg: (p.message || p.reason) + (miss ? ` (${t("counter.notRecognised", { list: miss })})` : ""), tone: "bad" })); return;
    }
    if (p.tool !== "record_sale") { setVoice((v) => ({ ...v, msg: t("counter.notSale"), tone: "" })); return; }
    const a = p.args;
    setCart(a.items.map((l) => {
      const it = byName[l.name.toLowerCase()];
      return { name: it?.name || l.name, qty: l.qty, unit_price: l.unit_price || "", sale_price: it?.sale_price || 0, stock: it?.stock };
    }));
    setKind(a.kind);
    const c = customers.find((x) => x.code === a.customer_id) || customers.find((x) => x.name.toLowerCase() === (a.customer_name || "").toLowerCase());
    setCustomer(c?.code || "");
    setPaid(a.paid != null && a.kind === "credit" ? String(a.paid) : "");
    const notes = [];
    if (p.unmatched?.length) notes.push(t("counter.notRecognised", { list: p.unmatched.join(", ") }));
    if (p.unmatched_customer) notes.push(t("counter.customerWalkIn", { name: p.unmatched_customer }));
    setVoice((v) => ({ ...v, msg: res.preview_error || [t("counter.filled"), ...notes].join(" "), tone: res.preview_error ? "bad" : "ok" }));
  }

  async function handleVoice(call) {
    setVoice({ state: "busy", heard: "", msg: "", tone: "" }); setLimitHit(false);
    try {
      const res = await call();
      setVoice({ state: "idle", heard: res.transcript, msg: "", tone: "" });
      applyProposal(res);
      me.reload();
    } catch (e) {
      if (e.status === 402) setLimitHit(true);
      setVoice({ state: "idle", heard: "", msg: e.status === 0 ? t("common.offline") : e.message, tone: "bad" });
    }
  }

  async function toggleMic() {
    if (voice.state === "rec") { rec.current?.stop(); return; }
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") { setVoice((v) => ({ ...v, msg: t("counter.noMic"), tone: "bad" })); return; }
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch { setVoice((v) => ({ ...v, msg: t("counter.micDenied"), tone: "bad" })); return; }
    setStream(stream);
    const mr = new MediaRecorder(stream);
    const chunks = [];
    mr.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    mr.onstop = () => {
      stream.getTracks().forEach((x) => x.stop());
      if (gone.current) return;      // the person left the page while recording: release the mic, do not send the audio
      setStream(null);
      const blob = new Blob(chunks, { type: mr.mimeType || "audio/webm" });
      const form = new FormData();
      form.append("audio", blob, "voice.webm");
      form.append("lang", speech);
      handleVoice(() => api.upload("/voice/sale", form));
    };
    rec.current = mr; mr.start();
    setVoice({ state: "rec", heard: "", msg: "", tone: "" });
  }
  const [speech, setSpeech2] = useState(() => { try { return localStorage.getItem("dukandar.speech") || "ur"; } catch { return "ur"; } });
  const setSpeech = (v) => { setSpeech2(v); try { localStorage.setItem("dukandar.speech", v); } catch { /* private mode */ } };
  const gone = useRef(false);
  useEffect(() => { gone.current = false; return () => { gone.current = true; try { rec.current?.state === "recording" && rec.current.stop(); } catch { /* ignore */ } }; }, []);

  async function review(overrideAllow = allowOver) {
    setError("");
    if (!cart.length) return setError(t("counter.needItems"));
    if (kind === "credit" && !customer) return setError(t("counter.needCustomer"));
    setBusy(true);
    try {
      const r = await api.tool("record_sale", buildArgs(cart, kind, customer, paid, { dry_run: true, allow_over_limit: overrideAllow }));
      setOldPaid("");
      setPreview(r);
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  async function receiveOld() {
    const a = Math.round(Number(recv) || 0);
    if (!(a > 0)) return setError(t("galla.badNumber"));
    setRecvBusy(true); setError("");
    try { await api.tool("manage_credit", { action: "payment", customer_id: customer, amount: a }); toast.show(t("counter.recvDone")); setRecv(""); cust.reload(); }
    catch (e) { setError(e.message); } finally { setRecvBusy(false); }
  }

  const saleKey = useRef(null);   // one key per sale: a double tap or a retry after a bad network cannot record it twice
  async function confirm() {
    if (busy) return;
    setBusy(true);
    saleKey.current = saleKey.current || newKey();
    try {
      const r = await api.post("/sales/receipt", buildArgs(cart, kind, customer, paid, { confirmed: true, allow_over_limit: allowOver }), { key: saleKey.current });
      saleKey.current = null;
      if (r.needs_confirmation) { setPreview(r.preview); return; }
      try { sessionStorage.setItem(`counter.receipt.${r.sale.sale_id}`, JSON.stringify(r)); } catch { /* ignore */ }
      const back = Math.round(Number(String(oldPaid).replace(/,/g, "")) || 0);
      if (back > 0 && customer) {       // the customer also pays back old credit: recorded as a separate payment on his khata
        try { await api.tool("manage_credit", { action: "payment", customer_id: customer, amount: back }); toast.show(t("counter.oldPaidSaved")); }
        catch (e2) { toast.error(`${t("counter.oldPaidFailed")} ${e2.message}`); }
      }
      toast.show(t("counter.saved"));
      setPreview(null); clear();
      nav(`/counter/receipt/${r.sale.sale_id}`, { state: r });
    } catch (e) { if (e.status !== 0) saleKey.current = null; setPreview(null); setError(e.message); } finally { setBusy(false); }
  }

  const filtered = items.filter((i) => `${i.name} ${i.aliases || ""}`.toLowerCase().includes(q.toLowerCase()));
  const overLimitErr = /limit/i.test(error) && !allowOver;

  return (
    <div className="page">
      <PageHeader title={t("counter.title")} subtitle={t("counter.sub")} />
      <div className="ct-grid">
        <div className="stack">
          <Card title={<span className="row" style={{ gap: 8 }}>{t("counter.voice")} <Badge tone="info">{t("model.badge")}</Badge></span>}>
            <VoicePanel speech={speech} setSpeech={setSpeech} voice={voice} stream={stream} onToggle={toggleMic} typed={typed} setTyped={setTyped} limitHit={limitHit} examples={[t("counter.ex1"), t("counter.ex2"), t("counter.ex3")]}
              onText={() => { if (typed.trim()) handleVoice(() => api.post("/voice/text", { transcript: typed.trim() })); }} />
          </Card>
        </div>

        <Card title={t("counter.manual")} action={<Button size="sm" variant="secondary" icon="plus" onClick={() => setPicker(true)}>{t("counter.addItem")}</Button>}>
          {!cart.length ? (
            <EmptyState icon="box" title={t("counter.cartEmpty")}>{t("counter.cartEmptyHint")}</EmptyState>
          ) : (
            <div>
              {cart.map((l, i) => (
                <div className="line" key={l.name}>
                  <div className="nm">{l.name}{l.stock != null && <div className="muted" style={{ fontSize: 12, fontWeight: 400 }}>{t("counter.stock")}: {l.stock}</div>}</div>
                  <input className="input" type="number" min="1" inputMode="numeric" value={l.qty} aria-label={t("counter.qty")} onChange={(e) => patch(i, { qty: e.target.value })} />
                  <input className="input" type="number" min="1" inputMode="numeric" value={l.unit_price} placeholder={String(l.sale_price || "")} aria-label={t("counter.price")} onChange={(e) => patch(i, { unit_price: e.target.value })} />
                  <Button variant="ghost" size="sm" icon="trash" aria-label={t("counter.remove")} onClick={() => setCart((c) => c.filter((_, k) => k !== i))} />
                </div>
              ))}
            </div>
          )}

          <div className="stack" style={{ marginTop: 16 }}>
            <Segmented label="kind" value={kind} onChange={setKind} options={[{ value: "cash", label: t("counter.cash") }, { value: "credit", label: t("counter.credit") }]} />
            <div className="field">
              <label htmlFor="ct-cust">{t("counter.customer")}</label>
              <select id="ct-cust" className="input" value={customer} onChange={(e) => setCustomer(e.target.value)}>
                <option value="">{t("counter.noCustomer")}</option>
                {customers.map((c) => <option key={c.code} value={c.code}>{c.name} ({c.code}) · {rs(c.balance)}</option>)}
              </select>
              {sel && <span className="hint">{t("counter.balance")}: {rs(sel.balance)}</span>}
            </div>
            {sel && sel.balance > 0 && (
              <div className="field" style={{ background: "var(--surface-2, #f6f3ea)", borderRadius: 12, padding: 12 }}>
                <label htmlFor="ct-recv">{t("counter.recvTitle")}</label>
                <div className="row" style={{ flexWrap: "nowrap", gap: 8 }}>
                  <Input id="ct-recv" inputMode="numeric" placeholder="0" value={recv} onChange={(e) => setRecv(e.target.value.replace(/\D/g, "").slice(0, 9))} />
                  <Button type="button" variant="secondary" onClick={() => setRecv(String(sel.balance))}>{t("counter.recvFull")}</Button>
                  <Button type="button" loading={recvBusy} disabled={!(Number(recv) > 0)} onClick={receiveOld}>{t("counter.recvBtn")}</Button>
                </div>
                <span className="hint">{t("counter.recvHint")}</span>
              </div>)}
            {kind === "credit" && (
              <div className="field">
                <label htmlFor="ct-paid">{t("counter.paid")}</label>
                <Input id="ct-paid" type="number" min="0" inputMode="numeric" value={paid} placeholder="0" onChange={(e) => setPaid(e.target.value)} />
                <span className="hint">{t("counter.paidHint")}</span>
              </div>
            )}
            <div>
              <div className="sum big"><span>{t("counter.total")}</span><span>{rs(total)}</span></div>
              {kind === "credit" && <div className="sum muted"><span>{t("counter.owed")}</span><span>{rs(Math.max(0, total - paidNum))}</span></div>}
            </div>
            {error && <div className="notice bad" role="alert">{error}{overLimitErr && <div style={{ marginTop: 8 }}><Button size="sm" variant="secondary" onClick={() => { setAllowOver(true); review(true); }}>{t("counter.allowOver")}</Button></div>}</div>}
            <div className="row" style={{ flexWrap: "nowrap" }}>
              <Button size="lg" block loading={busy && !preview} onClick={() => review()} disabled={!cart.length}>{t("counter.review")}</Button>
              {cart.length > 0 && <Button size="lg" variant="secondary" onClick={clear}>{t("counter.clear")}</Button>}
            </div>
          </div>
        </Card>
      </div>

      <Sheet open={picker} onClose={() => setPicker(false)} title={t("counter.pickItem")}>
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("counter.searchItem")} aria-label={t("counter.searchItem")} autoFocus />
        <div className="picker">
          {inv.loading && !inv.data ? <Skeleton h={120} /> : filtered.length === 0 ? <EmptyState icon="search" title={t("common.noData")} /> :
            filtered.map((i) => (
              <button key={i.id} className="pick" onClick={() => addItem(i)} disabled={i.stock <= 0}>
                <span><b>{i.name}</b><div className="muted" style={{ fontSize: 13 }}>{t("counter.stock")}: {i.stock}</div></span>
                <span>{rs(i.sale_price)}</span>
              </button>))}
        </div>
      </Sheet>

      <Sheet open={!!preview} onClose={() => setPreview(null)} title={t("counter.confirmTitle")}
        footer={<><Button variant="secondary" onClick={() => setPreview(null)}>{t("common.cancel")}</Button><Button loading={busy} onClick={confirm}>{t("counter.confirmSave")}</Button></>}>
        {preview && (
          <div className="stack">
            {preview.total > HIGH && <div className="notice">{t("counter.confirmHigh")}</div>}
            {preview.warning === "over_limit" && <div className="notice bad">{t("counter.overLimit")}</div>}
            <div className="row between"><b>{preview.customer || t("counter.noCustomer")}</b><Badge tone={preview.kind === "credit" ? "warn" : ""}>{t(`counter.${preview.kind}`)}</Badge></div>
            <div>
              {preview.lines.map((l) => <div className="sum" key={l.name}><span>{l.name} × {l.qty}</span><span>{rs(l.line_total)}</span></div>)}
              <div className="sum big"><span>{t("counter.total")}</span><span>{rs(preview.total)}</span></div>
              <div className="sum"><span>{t("counter.paid")}</span><span>{rs(preview.paid)}</span></div>
              {preview.owed_now > 0 && <div className="sum"><span>{t("counter.owed")}</span><span>{rs(preview.owed_now)}</span></div>}
              {preview.customer && <div className="sum muted"><span>{t("counter.previous")}</span><span>{rs(preview.previous_balance)}</span></div>}
              {preview.customer && (preview.previous_balance > 0 || preview.owed_now > 0) && (
                <div style={{ marginTop: 10 }}>
                  <Field label={t("counter.oldPaid")} hint={t("counter.oldPaidHint")}>{(x) => <Input {...x} inputMode="numeric" placeholder="0" value={oldPaid} onChange={(e) => setOldPaid(e.target.value.replace(/\D/g, "").slice(0, 9))} />}</Field>
                  {Number(oldPaid) > 0 && <div className="sum muted" style={{ marginTop: 6 }}><span>{t("counter.afterBalance")}</span><span>{rs(Math.max(0, (preview.previous_balance || 0) + (preview.owed_now || 0) - Number(oldPaid)))}</span></div>}
                </div>)}
            </div>
          </div>
        )}
      </Sheet>
    </div>
  );
}
