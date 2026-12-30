import { useState } from "react";
import { Badge, Card, ErrorState, PageHeader, Skeleton } from "../../ui";
import { useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { useMe } from "../../lib/me";
import UsageCard from "./UsageCard";
import PlanCards, { SoonScreen } from "./PlanCards";
import "./core.css";

export default function Plan() {
  const t = useT();
  const me = useMe();
  const { data, error, reload } = useApi("/plans");
  const [soon, setSoon] = useState(null);
  if (error && !data) return <ErrorState error={error} onRetry={reload} />;
  if (!data || !me.data) return <div className="stack"><Skeleton h={40} w="30%" /><Skeleton h={200} /></div>;
  const m = me.data;
  const pct = m.voice_limit ? Math.min(100, (m.voice_used / m.voice_limit) * 100) : 0;
  return (
    <div className="page">
      <PageHeader title={t("plan.title")} subtitle={t("plan.sub")} />
      <Card title={t("plan.voiceUsed")}>
        <div className="row between" style={{ marginBottom: 8 }}><b>{m.voice_used}{m.voice_limit ? ` / ${m.voice_limit}` : ""}</b><Badge>{t(`plan.name.${m.plan}`)}</Badge></div>
        <div className="meter" role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}><i style={{ width: m.voice_limit ? `${pct}%` : "100%" }} /></div>
        {!m.voice_limit && <p className="muted" style={{ marginTop: 8 }}>{t("plan.unlimited")}</p>}
      </Card>
      <UsageCard />
      <PlanCards plans={data.plans} current={data.current} onPick={(k) => setSoon(k)} />
      <p className="choose-note">{t("plans.note")}</p>
      {soon && <SoonScreen plan={soon} onBack={() => setSoon(null)} />}
    </div>
  );
}
