import { useEffect, useState } from "react";
import { Badge, Button, Card, ErrorState, Field, Input, PageHeader, Segmented, Skeleton, Stat, useToast } from "../../ui";
import { useT } from "../../i18n";
import { api } from "../../lib/api";
import { useApi } from "../../lib/useApi";
import { rs, today, dayLabel } from "../../lib/format";
import "./profit.css";

const iso = (d) => d.toISOString().slice(0, 10);
const ago = (n) => { const d = new Date(); d.setDate(d.getDate() - n); return iso(d); };

function Bars({ days }) {
  const t = useT();
  const W = 560, H = 180, pad = 22;
  const max = Math.max(1, ...days.map((d) => Math.max(d.sales, d.cogs + d.expenses)));
  const min = Math.min(0, ...days.map((d) => d.net_profit));
  const range = max - min || 1;
  const y = (v) => H - pad - ((v - min) / range) * (H - pad * 2);
  const bw = (W - 20) / days.length;
  return (
    <>
      <svg className="pf-chart" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={t("profit.chart")}>
        <line x1="0" x2={W} y1={y(0)} y2={y(0)} stroke="var(--border-strong)" />
        {days.map((d, i) => {
          const x = 10 + i * bw;
          const h = Math.max(2, y(0) - y(d.sales));
          const nh = Math.abs(y(d.net_profit) - y(0));
          return (
            <g key={d.day}>
              <rect className="bar" x={x + bw * 0.12} width={bw * 0.36} y={y(d.sales)} height={h} rx="3" fill="var(--primary)" style={{ animationDelay: `${i * 20}ms` }}><title>{`${d.day}: ${rs(d.sales)}`}</title></rect>
              <rect className="bar" x={x + bw * 0.52} width={bw * 0.36} y={d.net_profit >= 0 ? y(d.net_profit) : y(0)} height={Math.max(2, nh)} rx="3" fill={d.net_profit >= 0 ? "var(--info)" : "var(--danger)"} style={{ animationDelay: `${i * 20 + 10}ms` }}><title>{`${d.day}: ${rs(d.net_profit)}`}</title></rect>
            </g>
          );
        })}
      </svg>
      <div className="pf-legend"><span><i style={{ background: "var(--primary)" }} />{t("profit.sales")}</span><span><i style={{ background: "var(--info)" }} />{t("profit.net")}</span></div>
    </>
  );
}

export default function Profit() {
  const t = useT();
  const toast = useToast();
  const [range, setRange] = useState("today");
  const [day, setDay] = useState(today());
  const [custom, setCustom] = useState({ from: ago(6), to: today() });
  const [state, setState] = useState({ loading: true, data: null, error: null });
  const [text, setText] = useState(null);

  const isDay = range === "today" || range === "day";
  const span = range === "week" ? [ago(6), today()] : range === "month" ? [ago(29), today()] : range === "custom" ? [custom.from, custom.to] : null;

  useEffect(() => {
    let alive = true;
    setState((s) => ({ ...s, loading: true, error: null })); setText(null);
    const p = isDay ? api.get(`/reports/daily?day=${range === "today" ? today() : day}`) : api.get(`/reports/range?from=${span[0]}&to=${span[1]}`);
    p.then((data) => alive && setState({ loading: false, data, error: null })).catch((error) => alive && setState((s) => ({ loading: false, data: s.data, error })));
    return () => { alive = false; };
  }, [range, day, custom.from, custom.to]); // eslint-disable-line

  const d = state.data;
  const dayParam = range === "today" ? today() : day;
  async function getText() {
    try { const r = await api.get(`/reports/closing-text?day=${dayParam}`); setText(r.text); } catch (e) { toast.error(e.message); }
  }
  async function copy() {
    try { await navigator.clipboard.writeText(text); toast.show(t("profit.copied")); } catch { toast.error(t("profit.copyFail")); }
  }
  async function dl(kind) {
    try { await api.download(`/reports/daily.${kind}?day=${dayParam}`, `profit-${dayParam}.${kind}`); } catch (e) { toast.error(e.message); }
  }
  const maxCat = Math.max(1, ...(d?.expense_breakdown || []).map((x) => x.amount));
  const series = d ? (d.days || d.trend_7d || []) : [];

  return (
    <div className="page">
      <PageHeader title={t("profit.title")} subtitle={t("profit.sub")} />
      <div className="row">
        <Segmented value={range} onChange={setRange} label={t("profit.title")} options={[{ value: "today", label: t("common.today") }, { value: "day", label: t("profit.pickDay") }, { value: "week", label: t("profit.week") }, { value: "month", label: t("profit.month") }, { value: "custom", label: t("profit.custom") }]} />
        {range === "day" && <Input type="date" style={{ width: 170 }} aria-label={t("profit.pickDay")} max={today()} value={day} onChange={(e) => e.target.value && setDay(e.target.value)} />}
        {range === "custom" && <><Input type="date" style={{ width: 160 }} aria-label={t("profit.from")} value={custom.from} max={custom.to} onChange={(e) => e.target.value && setCustom({ ...custom, from: e.target.value })} /><Input type="date" style={{ width: 160 }} aria-label={t("profit.to")} value={custom.to} min={custom.from} max={today()} onChange={(e) => e.target.value && setCustom({ ...custom, to: e.target.value })} /></>}
      </div>
      {state.error && !d ? <ErrorState error={state.error} onRetry={() => setRange(range)} /> : state.loading && !d ? <><Skeleton h={120} /><Skeleton h={200} /></> : d && (
        <div className="stack" style={{ opacity: state.loading ? .6 : 1, transition: "opacity .2s" }}>
          <Card className={`pf-net ${d.net_profit < 0 ? "loss" : ""}`}>
            <small style={{ opacity: .85 }}>{t("profit.net")} · {d.start === d.end ? d.start : `${d.start} → ${d.end}`}</small>
            <div className="big">{d.net_profit < 0 ? "−" : ""}{rs(Math.abs(d.net_profit))}</div>
            {d.margin_pct != null && <small>{t("profit.margin")} {d.margin_pct}%</small>}
          </Card>
          <div className="pf-hero">
            <Card><Stat label={t("profit.sales")} value={rs(d.sales)} hint={`${d.sales_count} ${t("profit.bills")}`} /></Card>
            <Card><Stat label={t("profit.cost")} value={rs(d.cogs)} /></Card>
            <Card><Stat label={t("profit.gross")} value={rs(d.gross_profit)} /></Card>
            <Card><Stat label={t("profit.expenses")} value={rs(d.expenses)} /></Card>
          </div>
          <Card title={t("profit.formula")}>
            <div className="pf-lines">
              <div><span>{t("profit.sales")}</span><span>{rs(d.sales)}</span></div>
              <div><span>− {t("profit.cost")}</span><span>{rs(d.cogs)}</span></div>
              <div><span>− {t("profit.expenses")}</span><span>{rs(d.expenses)}</span></div>
              <div><span>= {t("profit.net")}</span><span style={{ color: d.net_profit < 0 ? "var(--danger)" : "var(--primary)" }}>{rs(d.net_profit)}</span></div>
            </div>
            <div className="row" style={{ marginTop: 10 }}><Badge tone="neutral">{t("profit.cash")}: {rs(d.cash_received)}</Badge><Badge tone="warn">{t("profit.udhaar")}: {rs(d.udhaar_given)}</Badge></div>
          </Card>
          {series.length > 1 && <Card title={t("profit.trend")}><Bars days={series} /></Card>}
          <div className="grid cols-2">
            <Card title={t("profit.topItems")}>
              {!(d.top_items || []).length ? <div className="muted">{t("common.noData")}</div> : d.top_items.map((x) => <div key={x.name} className="pf-lines"><div><span>{x.name} <small className="muted">×{x.qty}</small></span><b>{rs(x.profit)}</b></div></div>)}
            </Card>
            <Card title={t("profit.expenseBreakdown")}>
              {!(d.expense_breakdown || []).length ? <div className="muted">{t("common.noData")}</div> : d.expense_breakdown.map((x) => (
                <div className="pf-bar-row" key={x.category}><span>{t(`expenses.cat.${x.category}`)}</span><div className="pf-track"><i style={{ width: `${(x.amount / maxCat) * 100}%` }} /></div><b>{rs(x.amount)}</b></div>
              ))}
            </Card>
          </div>
          {isDay && d.ledger_check && <Card><div className="row"><Badge tone={d.ledger_check.ok ? "" : "danger"}>{d.ledger_check.ok ? t("profit.ledgerOk") : t("profit.ledgerBad")}</Badge></div></Card>}
          {isDay && (
            <Card title={t("profit.share")}>
              <div className="row">
                <Button variant="secondary" icon="send" onClick={getText}>{t("profit.closingText")}</Button>
                <Button variant="secondary" icon="download" onClick={() => dl("csv")}>CSV</Button>
                <Button variant="secondary" icon="file" onClick={() => dl("pdf")}>PDF</Button>
              </div>
              {text && <div className="stack" style={{ marginTop: 12 }}><pre className="pf-text">{text}</pre><div><Button size="sm" icon="check" onClick={copy}>{t("profit.copy")}</Button></div></div>}
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
