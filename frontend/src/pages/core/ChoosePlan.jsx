import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Icon, ErrorState, Skeleton, useToast } from "../../ui";
import { useI18n, useT, LANGS } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { useMe } from "../../lib/me";
import { api } from "../../lib/api";
import { logout } from "../../lib/session";
import PlanCards, { SoonScreen } from "./PlanCards";
import "./core.css";

/** Shown once after sign-up (and after the first login of older accounts). Only the Free plan can be started today. */
export default function ChoosePlan() {
  const t = useT();
  const toast = useToast();
  const nav = useNavigate();
  const me = useMe();
  const { lang, setLang } = useI18n();
  const { data, error, reload } = useApi("/plans");
  const [soon, setSoon] = useState(null);
  const [busy, setBusy] = useState("");

  async function free() {
    setBusy("starter");
    try { await api.post("/me/choose-plan", { plan: "starter" }); await me.reload(); nav("/dashboard", { replace: true }); }
    catch (e) { toast.error(e.message); } finally { setBusy(""); }
  }
  const pick = (key) => (key === "starter" ? free() : setSoon(key));

  return (
    <div className="choose">
      <header className="choose-bar">
        <div className="brand" style={{ padding: 0 }}><span className="logo"><Icon name="store" size={20} /></span><span>{t("app.name")}</span></div>
        <span style={{ flex: 1 }} />
        <select className="select" value={lang} onChange={(e) => setLang(e.target.value)} aria-label={t("top.language")}>{LANGS.map((l) => <option key={l} value={l}>{t(`lang.${l}`)}</option>)}</select>
        <button className="btn btn-ghost btn-sm" onClick={() => logout()}><Icon name="logout" size={16} />{t("auth.signOut")}</button>
      </header>
      <main className="choose-body">
        <div className="choose-head">
          <Badge2 text={t("plans.welcome", { name: me.data?.owner || "" })} />
          <h1>{t("plans.chooseTitle")}</h1>
          <p>{t("plans.chooseSub")}</p>
        </div>
        {error && !data ? <ErrorState error={error} onRetry={reload} />
          : !data ? <div className="plan-cards">{[0, 1, 2, 3].map((i) => <Skeleton key={i} h={420} />)}</div>
          : <PlanCards plans={data.plans} current={null} onPick={pick} busy={busy} />}
        <p className="choose-note">{t("plans.note")}</p>
      </main>
      {soon && <SoonScreen plan={soon} onBack={() => setSoon(null)} onFree={free} busy={busy === "starter"} />}
    </div>
  );
}

function Badge2({ text }) { return text.trim() ? <span className="choose-hello">{text}</span> : null; }
