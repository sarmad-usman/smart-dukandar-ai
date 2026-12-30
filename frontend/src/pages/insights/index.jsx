import { useState } from "react";
import { Badge, Card, EmptyState, ErrorState, PageHeader, Skeleton } from "../../ui";
import { useT } from "../../i18n";
import { rs } from "../../lib/format";
import { BandChart, Donut, Meter } from "../dashboard/charts";
import { ForecastCard, DemandCard, SEG_COLOR, RISK_TONE } from "../dashboard";
import { MlCard, modelName, useGet, useItemForecasts, useLocaleDay, useReason } from "../dashboard/ml";
import "../dashboard/dashboard.css";

const TABS = ["forecast", "restock", "customers", "prices", "anomalies", "combos", "models"];

function Forecast() {
  const t = useT();
  const f = useGet("/ml/sales-forecast");
  const it = useItemForecasts();
  const rows = [...(it.rows || [])].sort((a, b) => b.expected_7d - a.expected_7d);
  return (
    <div className="stack">
      <ForecastCard ml={{ sales_forecast: f.data }} state={f} />
      <MlCard title={t("dashboard.demand")} model="Ridge" state={it} empty={!rows.length && t("dashboard.noItems")}>
        <div className="tbl-wrap"><table className="table"><thead><tr><th>{t("insights.item")}</th><th className="r">{t("insights.stock")}</th><th className="r">{t("insights.expected7")}</th><th className="r">{t("insights.daysLeft")}</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.item}><td>{r.item}</td><td className="r">{r.stock}</td><td className="r">{Math.round(r.expected_7d)}</td><td className="r"><Badge tone={r.days_left != null && r.days_left < 7 ? "warn" : ""}>{r.days_left ?? "–"}</Badge></td></tr>)}</tbody></table></div>
      </MlCard>
    </div>
  );
}

function Restock() {
  const t = useT();
  const s = useGet("/insights/reorder");
  const rows = s.data || [];
  const total = rows.reduce((a, r) => a + r.est_cost, 0);
  return (
    <MlCard title={t("dashboard.restock")} model="Ridge" state={s} empty={!rows.length && t("insights.noRestock")}
      action={rows.length ? <Badge>{t("insights.totalCost")}: {rs(total)}</Badge> : null}>
      <div className="tbl-wrap"><table className="table"><thead><tr><th>{t("insights.item")}</th><th className="r">{t("insights.stock")}</th><th className="r">{t("insights.daysLeft")}</th><th className="r">{t("insights.need")}</th><th className="r">{t("insights.cost")}</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.item}><td>{r.item}</td><td className="r">{r.stock}</td><td className="r">{r.days_left ?? "–"}</td><td className="r"><b>{r.suggested_qty}</b></td><td className="r">{rs(r.est_cost)}</td></tr>)}</tbody></table></div>
    </MlCard>
  );
}

function Customers() {
  const t = useT();
  const reason = useReason();
  const risk = useGet("/insights/risk");
  const seg = useGet("/ml/segments");
  const counts = {};
  (seg.data || []).forEach((c) => { counts[c.segment] = (counts[c.segment] || 0) + 1; });
  const parts = Object.keys(SEG_COLOR).map((k) => ({ key: k, label: t(`insights.segment.${k}`), value: counts[k] || 0, color: SEG_COLOR[k] }));
  return (
    <div className="stack">
      <MlCard title={t("dashboard.risk")} model="Random Forest" state={risk} empty={!(risk.data || []).length && t("dashboard.riskEmpty")}>
        <ul className="list">
          {(risk.data || []).map((c) => (
            <li key={c.customer_id}><div className="grow"><b>{c.name}</b><span className="sub">{(c.reasons || []).map(reason).join(" · ")}</span>
              <Meter value={c.features?.limit_use ?? 0} label={t("insights.limitUse")} tone={c.risk === "High" ? "var(--danger)" : c.risk === "Medium" ? "var(--warn)" : "var(--chart-1)"} />
              <span className="sub">{t("insights.limitUse")} {Math.round((c.features?.limit_use || 0) * 100)}% · {t("insights.lastPaid")}: {c.features?.days_since_payment}</span></div>
              <div style={{ textAlign: "end" }}><div className="num">{rs(c.balance)}</div><Badge tone={RISK_TONE[c.risk]}>{t(`insights.risk.${c.risk}`)}</Badge></div></li>
          ))}
        </ul>
      </MlCard>
      <MlCard title={t("dashboard.segments")} model="KMeans" state={seg} empty={!(seg.data || []).length && t("common.noData")}>
        <div className="row" style={{ gap: 18, marginBottom: 12 }}><Donut parts={parts} label={t("dashboard.segments")} center={(seg.data || []).length} />
          <div className="legend" style={{ flexDirection: "column" }}>{parts.map((p) => <span key={p.key}><i style={{ background: p.color }} />{p.label}: <b style={{ color: "var(--text)" }}>{p.value}</b></span>)}</div></div>
        <div className="tbl-wrap"><table className="table"><thead><tr><th>{t("insights.customer")}</th><th>{t("insights.risk")}</th><th className="r">{t("insights.spend")}</th><th className="r">{t("insights.recency")}</th></tr></thead>
          <tbody>{(seg.data || []).map((c) => <tr key={c.customer_id}><td>{c.name}<div className="sub muted" style={{ fontSize: 12 }}>{reason(c.reason)}</div></td><td><Badge tone={c.segment === "at_risk" ? "danger" : c.segment === "loyal" ? "" : "info"}>{t(`insights.segment.${c.segment}`)}</Badge></td><td className="r">{rs(c.spend_90d)}</td><td className="r">{t("insights.daysAgo", { n: c.recency_days })}</td></tr>)}</tbody></table></div>
      </MlCard>
    </div>
  );
}

function Prices() {
  const t = useT();
  const s = useGet("/ml/price-suggestions");
  return (
    <MlCard title={t("dashboard.prices")} model="Ridge" state={s} empty={!(s.data || []).length && t("common.noData")}>
      <div className="tbl-wrap"><table className="table"><thead><tr><th>{t("insights.item")}</th><th className="r">{t("insights.now")}</th><th className="r">{t("insights.suggested")}</th><th className="r">{t("insights.elasticity")}</th><th className="r">{t("insights.gain")}</th></tr></thead>
        <tbody>{(s.data || []).map((p) => <tr key={p.item}><td>{p.item}</td><td className="r">{rs(p.current_price)}</td><td className="r"><b style={{ color: "var(--primary)" }}>{rs(p.suggested_price)}</b> <span className="muted">({p.change_pct > 0 ? "+" : ""}{p.change_pct}%)</span></td><td className="r">{p.est_elasticity}</td><td className="r">{rs(p.expected_gain)}</td></tr>)}</tbody></table></div>
    </MlCard>
  );
}

function Anomalies() {
  const t = useT();
  const day = useLocaleDay();
  const reason = useReason();
  const s = useGet("/ml/anomalies");
  const rows = s.data?.flagged || [];
  const max = Math.max(0.01, ...rows.map((r) => r.score));
  return (
    <MlCard title={t("dashboard.anomalies")} model="Isolation Forest" state={s} empty={!rows.length && t("dashboard.anomaliesEmpty")}>
      <ul className="list">{rows.map((a) => <li key={a.day}><div className="grow"><b>{day(a.day)} · {rs(a.sales)}</b><span className="sub">{(a.reasons || []).map(reason).join(" · ")}</span><Meter value={a.score / max} label={t("insights.score")} tone="var(--warn)" /></div><span className="num">{a.score}</span></li>)}</ul>
    </MlCard>
  );
}

function Combos() {
  const t = useT();
  const s = useGet("/insights/combos");
  const rules = s.data?.rules || [];
  return (
    <MlCard title={t("dashboard.combos")} model="Apriori" state={s} empty={!rules.length && t("insights.noCombos")} action={s.data?.source && s.data.source !== "none" ? <Badge tone="neutral">{t(`insights.source.${s.data.source}`)}</Badge> : null}>
      <ul className="list">{rules.map((r, i) => <li key={i}><div className="grow"><b>{t("insights.ifBuy")}: {r.if}</b><span className="sub">{t("insights.thenBuy")}: {r.then}</span><Meter value={r.confidence} label={r.then} tone="var(--chart-2)" /></div>
        <div style={{ textAlign: "end" }}><div className="num">{Math.round(r.confidence * 100)}%</div><Badge tone="info">{t("insights.lift", { v: r.lift })}</Badge></div></li>)}</ul>
    </MlCard>
  );
}

const nice = (k) => k.replace(/_/g, " ");
function Models() {
  const t = useT();
  const s = useGet("/ml/models");
  const list = Array.isArray(s.data) ? s.data : [];
  return (
    <div className="stack">
      <p className="muted">{t("insights.dataNote")}</p>
      {s.loading ? <Skeleton h={160} /> : s.error ? <ErrorState error={s.error} onRetry={s.reload} /> : list.map((m) => (
        <Card key={m.name}>
          <div className="card-head"><h3>{m.name}</h3><Badge tone="neutral"><b>{t("model.badge")}</b> · {m.algorithm}</Badge></div>
          <div className="metric-grid">
            {Object.entries(m.metrics || {}).filter(([, v]) => typeof v === "number").map(([k, v]) => <div className="metric" key={k}><small>{nice(k)}</small><b>{v}</b></div>)}
          </div>
          {m.metrics?.target_met !== undefined && <div style={{ marginTop: 10 }}><Badge tone={m.metrics.target_met ? "" : "warn"}>{m.metrics.target_met ? t("insights.targetMet") : t("insights.targetMissed")}</Badge></div>}
        </Card>
      ))}
    </div>
  );
}

const VIEWS = { forecast: Forecast, restock: Restock, customers: Customers, prices: Prices, anomalies: Anomalies, combos: Combos, models: Models };
export default function Insights() {
  const t = useT();
  const [tab, setTab] = useState("forecast");
  const View = VIEWS[tab];
  return (
    <div className="page">
      <PageHeader title={t("insights.title")} subtitle={t("insights.sub")} />
      <div className="tabs" role="tablist">{TABS.map((k) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>{t(`insights.tab.${k}`)}</button>)}</div>
      <div key={tab} className="page"><View /></div>
    </div>
  );
}
