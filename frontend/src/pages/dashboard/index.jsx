import { Link } from "react-router-dom";
import { Badge, Button, Card, EmptyState, ErrorState, Icon, PageHeader, Skeleton } from "../../ui";
import { useT } from "../../i18n";
import { useMe } from "../../lib/me";
import { rs, num } from "../../lib/format";
import { BandChart, BarChart, Donut, Meter } from "./charts";
import { MlCard, modelName, useGet, useItemForecasts, useLocaleDay, useReason } from "./ml";
import "./dashboard.css";

export const SEG_COLOR = { new: "var(--chart-2)", regular: "var(--chart-1)", loyal: "var(--chart-3)", at_risk: "var(--danger)" };
export const RISK_TONE = { High: "danger", Medium: "warn", Safe: "" };

function Kpi({ icon, label, value, sub, tone }) {
  return (
    <Card className="kpi hoverable">
      <span className="ic"><Icon name={icon} size={18} /></span>
      <div className="stat"><span className="label">{label}</span><span className="value" style={tone ? { color: tone } : undefined}>{value}</span>{sub && <span className="muted" style={{ fontSize: 13 }}>{sub}</span>}</div>
    </Card>
  );
}

export function ForecastCard({ ml, state, delay }) {
  const t = useT();
  const day = useLocaleDay();
  const f = ml?.sales_forecast;
  const pts = (f?.days || []).map((d) => ({ label: day(d.date), value: d.expected, lower: d.lower, upper: d.upper }));
  return (
    <MlCard className="s8" title={t("dashboard.forecast")} model={modelName(f?.method)} state={state} delay={delay} empty={!pts.length && t("common.noData")}>
      <div className="row between" style={{ marginBottom: 8 }}>
        <div className="stat"><span className="label">{t("dashboard.forecastTotal")}</span><span className="value">{rs(f?.total)}</span></div>
        <div className="legend"><span><i style={{ background: "var(--chart-1)" }} />{t("dashboard.expected")}</span><span><i style={{ background: "var(--chart-1)", opacity: .3 }} />{t("dashboard.range")}</span></div>
      </div>
      <BandChart points={pts} label={t("dashboard.chartLabel", { t: t("dashboard.forecast") })} format={(v) => (v >= 1000 ? `${Math.round(v / 100) / 10}k` : Math.round(v))} />
    </MlCard>
  );
}

export function DemandCard({ delay, limit = 6 }) {
  const t = useT();
  const st = useItemForecasts();
  const rows = [...(st.rows || [])].sort((a, b) => (b.expected_7d) - (a.expected_7d)).slice(0, limit);
  const max = Math.max(1, ...rows.map((r) => r.expected_7d));
  return (
    <MlCard className="s4" title={t("dashboard.demand")} model="Ridge" state={st} delay={delay} empty={!rows.length && t("dashboard.noItems")}
      action={<Link className="pill-btn" to="/insights">{t("dashboard.viewAll")}</Link>}>
      <ul className="list">
        {rows.map((r) => (
          <li key={r.item}><div className="grow"><b>{r.item}</b><Meter value={r.expected_7d / max} label={r.item} /></div><span className="num">{t("dashboard.units", { n: Math.round(r.expected_7d) })}</span></li>
        ))}
      </ul>
    </MlCard>
  );
}

export function RestockCard({ list, state, delay, limit = 5 }) {
  const t = useT();
  const rows = (list || []).slice(0, limit);
  return (
    <MlCard className="s4" title={t("dashboard.restock")} model="Ridge" state={state} delay={delay} empty={!rows.length && t("dashboard.restockEmpty")}
      action={<Link className="pill-btn" to="/inventory">{t("dashboard.viewAll")}</Link>}>
      <ul className="list">
        {rows.map((r) => (
          <li key={r.item}><span className="dot-tone" style={{ background: r.days_left != null && r.days_left < 3 ? "var(--danger)" : "var(--warn)" }} />
            <div className="grow"><b>{r.item}</b><span className="sub">{t("dashboard.daysLeft", { n: r.days_left ?? "–" })}</span></div>
            <span className="num">{t("dashboard.buy", { n: r.suggested_qty })}</span></li>
        ))}
      </ul>
    </MlCard>
  );
}

export function RiskCard({ list, state, delay, limit = 4 }) {
  const t = useT();
  const reason = useReason();
  const rows = (list || []).filter((c) => c.balance > 0).slice(0, limit);
  return (
    <MlCard className="s4" title={t("dashboard.risk")} model="Random Forest" state={state} delay={delay} empty={!rows.length && t("dashboard.riskEmpty")}
      action={<Link className="pill-btn" to="/udhaar">{t("dashboard.viewAll")}</Link>}>
      <ul className="list">
        {rows.map((c) => (
          <li key={c.customer_id}><div className="grow"><b>{c.name}</b><span className="sub">{reason(c.reasons?.[0])}</span></div>
            <div style={{ textAlign: "end" }}><div className="num">{rs(c.balance)}</div><Badge tone={RISK_TONE[c.risk]}>{t(`insights.risk.${c.risk}`)}</Badge></div></li>
        ))}
      </ul>
    </MlCard>
  );
}

export function AnomalyCard({ data, state, delay, limit = 4 }) {
  const t = useT();
  const day = useLocaleDay();
  const reason = useReason();
  const rows = (data?.flagged || []).slice(0, limit);
  return (
    <MlCard className="s4" title={t("dashboard.anomalies")} model="Isolation Forest" state={state} delay={delay} empty={!rows.length && t("dashboard.anomaliesEmpty")}
      action={<Link className="pill-btn" to="/insights">{t("dashboard.viewAll")}</Link>}>
      <ul className="list">
        {rows.map((a) => (
          <li key={a.day}><span className="dot-tone" style={{ background: "var(--warn)" }} /><div className="grow"><b>{day(a.day)}</b><span className="sub">{reason(a.reasons?.[0])}</span></div><span className="num">{rs(a.sales)}</span></li>
        ))}
      </ul>
    </MlCard>
  );
}

export function SegmentCard({ list, state, delay }) {
  const t = useT();
  const counts = {};
  (list || []).forEach((c) => { counts[c.segment] = (counts[c.segment] || 0) + 1; });
  const parts = Object.keys(SEG_COLOR).map((k) => ({ key: k, label: t(`insights.segment.${k}`), value: counts[k] || 0, color: SEG_COLOR[k] }));
  return (
    <MlCard className="s4" title={t("dashboard.segments")} model="KMeans" state={state} delay={delay} empty={!(list || []).length && t("common.noData")}>
      <div className="row" style={{ gap: 18, flexWrap: "nowrap" }}>
        <Donut parts={parts} label={t("dashboard.segments")} center={(list || []).length} />
        <div className="legend" style={{ flexDirection: "column" }}>{parts.map((p) => <span key={p.key}><i style={{ background: p.color }} />{p.label}: <b style={{ color: "var(--text)" }}>{p.value}</b></span>)}</div>
      </div>
    </MlCard>
  );
}

export function PriceCard({ list, state, delay, limit = 4 }) {
  const t = useT();
  const rows = (list || []).slice(0, limit);
  return (
    <MlCard className="s6" title={t("dashboard.prices")} model="Ridge" state={state} delay={delay} empty={!rows.length && t("common.noData")}
      action={<Link className="pill-btn" to="/inventory">{t("dashboard.viewAll")}</Link>}>
      <ul className="list">
        {rows.map((p) => (
          <li key={p.item}><div className="grow"><b>{p.item}</b><span className="sub">{rs(p.current_price)} → <b style={{ color: "var(--primary)" }}>{rs(p.suggested_price)}</b> ({p.change_pct > 0 ? "+" : ""}{p.change_pct}%)</span></div>
            <span className="sub" style={{ textAlign: "end" }}>{t("dashboard.pricesGain", { v: rs(p.expected_gain) })}</span></li>
        ))}
      </ul>
    </MlCard>
  );
}

export function ComboCard({ data, state, delay, limit = 4 }) {
  const t = useT();
  const rows = (data?.rules || []).slice(0, limit);
  return (
    <MlCard className="s6" title={t("dashboard.combos")} model="Apriori" state={state} delay={delay} empty={!rows.length && t("insights.noCombos")}>
      <ul className="list">
        {rows.map((r, i) => (
          <li key={i}><div className="grow"><b>{r.if} + {r.then}</b><span className="sub">{t("dashboard.combosConf", { p: Math.round(r.confidence * 100) })}</span><Meter value={r.confidence} label={`${r.if} ${r.then}`} tone="var(--chart-2)" /></div><Badge tone="info">{t("insights.lift", { v: r.lift })}</Badge></li>
        ))}
      </ul>
    </MlCard>
  );
}
import StartDay from "./StartDay";

export default function Dashboard() {
  const t = useT();
  const me = useMe();
  const day = useLocaleDay();
  const dash = useGet("/dashboard");
  const d = dash.data;
  const ml = d?.ml;
  const trend = (d?.trend_7d || []).map((x) => ({ label: day(x.day), sales: x.sales, net: x.net_profit }));
  return (
    <div className="page">
      <PageHeader title={t("dashboard.title")} subtitle={t("dashboard.greeting", { shop: me.data?.shop_name || "" })}
        actions={<Button variant="secondary" size="sm" icon="refresh" onClick={dash.reload} loading={dash.loading && !!d}>{t("dashboard.refresh")}</Button>} />
      <StartDay onDone={dash.reload} />
      {dash.error && !d ? <ErrorState error={dash.error} onRetry={dash.reload} /> : (
        <>
          <div className="kpis">
            {!d ? [0, 1, 2, 3].map((i) => <Card key={i}><Skeleton h={64} /></Card>) : <>
              <Kpi icon="dollar" label={t("dashboard.sales")} value={rs(d.today.sales)} sub={t("dashboard.bills", { n: d.today.sales_count })} />
              <Kpi icon="trend" label={t("dashboard.profit")} value={rs(d.today.net_profit)} sub={t("dashboard.expenses", { v: rs(d.today.expenses) })} tone={d.today.net_profit < 0 ? "var(--danger)" : undefined} />
              <Kpi icon="wallet" label={t("dashboard.cash")} value={rs(d.cash?.expected_cash)} />
              <Kpi icon="book" label={t("dashboard.udhaar")} value={rs(d.udhaar_outstanding)} sub={`${t("dashboard.stockValue")}: ${rs(d.stock_totals?.value_at_cost)}`} />
            </>}
          </div>
          <div className="dash-grid">
            <ForecastCard ml={ml} state={{ loading: !d, error: ml?.sales_forecast?.error ? { message: ml.sales_forecast.error } : null, reload: dash.reload }} delay={0} />
            <Card className="s4" title={t("dashboard.trend")}>
              {!d ? <Skeleton h={180} /> : <BarChart w={340} rows={trend} series={[{ key: "sales", color: "var(--chart-1)", name: t("dashboard.sales7") }, { key: "net", color: "var(--chart-3)", name: t("dashboard.net7") }]} label={t("dashboard.chartLabel", { t: t("dashboard.trend") })} />}
              <div className="legend" style={{ marginTop: 8 }}><span><i style={{ background: "var(--chart-1)" }} />{t("dashboard.sales7")}</span><span><i style={{ background: "var(--chart-3)" }} />{t("dashboard.net7")}</span></div>
            </Card>
            <DemandCard delay={60} />
            <RestockCard list={ml?.reorder_suggestions} state={{ loading: !d, reload: dash.reload }} delay={100} />
            <RiskCard list={ml?.customer_risk} state={{ loading: !d, reload: dash.reload }} delay={140} />
            <AnomalyCard data={ml?.anomalies} state={{ loading: !d, reload: dash.reload }} delay={180} />
            <SegmentCard list={ml?.segments} state={{ loading: !d, reload: dash.reload }} delay={220} />
            <PriceCard list={ml?.price_suggestions} state={{ loading: !d, reload: dash.reload }} delay={260} />
            <ComboCard data={ml?.combos} state={{ loading: !d, reload: dash.reload }} delay={300} />
          </div>
          {d?.recurring_due?.length > 0 && (
            <Card title={t("dashboard.recurring")}>
              <ul className="list">{d.recurring_due.map((r) => <li key={r.id}><span className="dot-tone" style={{ background: "var(--warn)" }} /><div className="grow"><b>{r.label}</b><span className="sub">{t("dashboard.overdue", { n: r.overdue_days })}</span></div><span className="num">{r.needs_amount ? "—" : rs(r.suggested_amount)}</span></li>)}</ul>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
