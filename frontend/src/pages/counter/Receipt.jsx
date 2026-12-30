import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { Badge, Button, Card, Icon, Input, PageHeader, Sheet, useToast } from "../../ui";
import { useI18n, useT } from "../../i18n";
import { api } from "../../lib/api";
import { useMe } from "../../lib/me";
import { rs } from "../../lib/format";
import "./counter.css";

/** The bill on screen: same layout as the PDF (green header with the logo, item table, totals). */
function Bill({ sale, shop, returned }) {
  const t = useT();
  const { lang } = useI18n();
  const loc = lang === "ur" ? "ur-PK" : "en-GB";
  const when = new Date(sale.created_at);
  const due = Math.max(0, sale.total - sale.paid);
  const status = returned ? "returned" : due > 0 ? "udhaar" : "paid";
  return (
    <div className="bill" id="receipt" dir="ltr">
      <div className="bill-head">
        <span className="bill-logo"><Icon name="store" size={30} /></span>
        <div className="bill-shop"><b>{shop?.shop_name}</b><small>{[shop?.city, shop?.contact].filter(Boolean).join(" · ")}</small>{shop?.email && <small>{shop.email}</small>}</div>
        <div className="bill-no"><small>{t("receipt.bill")}</small><b>{t("receipt.no")} {sale.sale_id}</b><small>{when.toLocaleDateString(loc, { day: "2-digit", month: "short", year: "numeric" })} {when.toLocaleTimeString(loc, { hour: "2-digit", minute: "2-digit" })}</small></div>
      </div>
      <div className="bill-body">
        <div className="bill-to"><div><small>{t("receipt.billedTo")}</small><b>{sale.customer || t("receipt.walkIn")}</b></div><span className={`bill-chip ${status}`}>{t(`receipt.status.${status}`)}</span></div>
        <table className="bill-table">
          <thead><tr><th>#</th><th>{t("receipt.item")}</th><th>{t("receipt.qty")}</th><th>{t("receipt.rate")}</th><th>{t("receipt.amount")}</th></tr></thead>
          <tbody>{sale.lines.map((l, i) => <tr key={i}><td>{i + 1}</td><td>{l.name}</td><td>{l.qty}</td><td>{Math.round(l.unit_price).toLocaleString("en-PK")}</td><td><b>{Math.round(l.line_total).toLocaleString("en-PK")}</b></td></tr>)}</tbody>
        </table>
        <div className="bill-totals">
          <div><span>{t("receipt.total")}</span><b className="big">{rs(sale.total)}</b></div>
          <div><span>{t("receipt.paid")}</span><b>{rs(sale.paid)}</b></div>
          <div><span>{t("receipt.thisBillDue")}</span><b className={due ? "due" : "okc"}>{rs(due)}</b></div>
          {sale.customer && <div className="sep"><span>{t("receipt.totalDue")}</span><b>{rs(sale.customer_balance)}</b></div>}
        </div>
      </div>
      <div className="bill-foot"><span className="bill-logo sm"><Icon name="store" size={14} /></span><span>{t("receipt.made")}</span></div>
    </div>
  );
}

export default function Receipt() {
  const t = useT();
  const toast = useToast();
  const me = useMe();
  const { id } = useParams();
  const loc = useLocation();
  const cached = loc.state || (() => { try { return JSON.parse(sessionStorage.getItem(`counter.receipt.${id}`) || "null"); } catch { return null; } })();
  const [loaded, setLoaded] = useState(null);
  const [loading, setLoading] = useState(!cached);
  useEffect(() => {
    if (cached) return;
    let alive = true;
    api.get(`/sales/${id}`).then((d) => { if (alive) setLoaded(d); }).catch(() => {}).finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps
  const data = cached || loaded;
  const sale = data?.sale;
  const [check, setCheck] = useState(null);
  const [ret, setRet] = useState(false);
  const [reason, setReason] = useState("");
  const [done, setDone] = useState(null);
  const returnedBefore = data?.returned || (data?.sale?.status === "returned" ? {} : null);
  const [busy, setBusy] = useState(false);
  const wa = data?.whatsapp?.url;

  async function verify() {
    setBusy(true);
    try { setCheck(await api.get(`/sales/${id}/verify`)); } catch (e) { toast.error(e.message); } finally { setBusy(false); }
  }
  async function doReturn() {
    setBusy(true);
    try {
      const r = await api.post(`/sales/${id}/return`, { reason });
      setDone(r); setRet(false);
      toast.show(t("counter.returnDone", { cash: r.refund_cash, credit: r.credit_reversed }));
    } catch (e) { toast.error(e.message); setRet(false); } finally { setBusy(false); }
  }
  const [pdfBusy, setPdfBusy] = useState(false);
  async function downloadPdf() {
    setPdfBusy(true);
    try { await api.download(`/sales/${id}/receipt.pdf`, `bill-${id}.pdf`); } catch (e) { toast.error(e.message); } finally { setPdfBusy(false); }
  }
  async function copy() {
    try { await navigator.clipboard.writeText(data.receipt_text); toast.show(t("counter.copied")); } catch { toast.error(t("common.error")); }
  }

  return (
    <div className="page">
      <PageHeader title={t("counter.receipt")} subtitle={t("counter.receiptNo", { id })}
        actions={<Link className="btn btn-primary no-print" to="/counter"><Icon name="plus" size={18} />{t("counter.newSale")}</Link>} />
      {sale ? (
        <div className="row" style={{ alignItems: "flex-start", gap: 20 }}>
          <Bill sale={sale} shop={me.data} returned={done || returnedBefore} />
          <div className="stack no-print" style={{ minWidth: 220 }}>
            {(done || returnedBefore) && <Badge tone="warn">{t("counter.returned")}</Badge>}
            {wa ? <a className="btn btn-primary" href={wa} target="_blank" rel="noreferrer"><Icon name="send" size={18} />{t("counter.whatsapp")}</a>
              : <Button disabled icon="send">{t("counter.noPhone")}</Button>}
            <Button variant="secondary" icon="download" loading={pdfBusy} onClick={downloadPdf}>{t("counter.downloadPdf")}</Button>
            <Button variant="secondary" icon="file" onClick={() => window.print()}>{t("counter.print")}</Button>
            <Button variant="secondary" icon="share" onClick={copy}>{t("counter.copy")}</Button>
          </div>
        </div>
      ) : (
        <Card><div className="row"><span className="stamp"><Icon name="file" /></span><p className="muted">{loading ? t("common.loading") : t("counter.receiptGone")}</p></div></Card>
      )}
      <Card className="no-print" title={t("counter.verify")}>
        <div className="row">
          <Button variant="secondary" icon="shield" loading={busy && !ret} onClick={verify}>{t("counter.verify")}</Button>
          <Button variant="danger" icon="undo" disabled={!!done || !!returnedBefore} onClick={() => setRet(true)}>{t("counter.return")}</Button>
        </div>
        {check && (
          <div style={{ marginTop: 14 }}>
            <Badge tone={check.ok ? "" : "danger"}>{check.ok ? t("counter.ledgerOk") : t("counter.ledgerBad")}</Badge>
            <ul className="checks" style={{ padding: 0, margin: "8px 0 0" }}>
              {check.checks.map((c) => <li key={c.name}><Icon name={c.ok ? "check" : "x"} size={16} style={{ color: c.ok ? "var(--primary)" : "var(--danger)" }} />{c.name}<span className="muted"> · {c.detail}</span></li>)}
            </ul>
          </div>
        )}
        {done && <p className="notice ok" style={{ marginTop: 12 }}>{t("counter.returnDone", { cash: done.refund_cash, credit: done.credit_reversed })}</p>}
      </Card>
      <Sheet open={ret} onClose={() => setRet(false)} title={t("counter.return")}
        footer={<><Button variant="secondary" onClick={() => setRet(false)}>{t("common.cancel")}</Button><Button variant="danger" loading={busy} onClick={doReturn}>{t("counter.return")}</Button></>}>
        <p>{t("counter.returnConfirm")}</p>
        <div className="field" style={{ marginTop: 12 }}><label htmlFor="rr">{t("counter.returnReason")}</label><Input id="rr" value={reason} onChange={(e) => setReason(e.target.value)} /></div>
      </Sheet>
    </div>
  );
}
