import { Badge, Button, Card, Icon } from "../../ui";
import { useT } from "../../i18n";
import { rs } from "../../lib/format";

const ORDER = ["starter", "standard", "pro", "business"];

/** Feature list per plan. Higher plans start with "Everything in <previous plan>". */
function features(key, p, t) {
  const voice = p.voice_limit ? t("plans.voice", { n: p.voice_limit.toLocaleString("en") }) : t("plans.voiceUnlimited");
  const shops = p.shops > 1 ? t("plans.shop.many", { n: p.shops }) : t("plans.shop.one", { n: p.shops });
  const prev = ORDER[ORDER.indexOf(key) - 1];
  const head = prev ? [t("plans.everything", { name: t(`plan.name.${prev}`) })] : [];
  const extra = {
    starter: ["plans.f.core", "plans.f.ai", "plans.f.langs", "plans.f.install"],
    standard: ["plans.f.reports", "plans.f.whatsapp", "plans.f.staff2", "plans.f.support"],
    pro: ["plans.f.staff5", "plans.f.itemFc", "plans.f.summary"],
    business: ["plans.f.combined", "plans.f.staff15", "plans.f.export", "plans.f.dedicated"],
  }[key].map((k) => t(k));
  return [...head, voice, shops, ...extra];
}

export default function PlanCards({ plans, current, onPick, busy }) {
  const t = useT();
  return (
    <div className="plan-cards">
      {ORDER.filter((k) => plans[k]).map((key) => {
        const p = plans[key];
        const isCurrent = current === key;
        return (
          <Card key={key} className={`plan-card-x ${p.available ? "is-free" : ""} ${key === "pro" ? "is-best" : ""} ${isCurrent ? "is-current" : ""}`} hoverable>
            <div className="plan-top">
              <h3>{t(`plan.name.${key}`)}</h3>
              {isCurrent ? <Badge>{t("plans.currentPlan")}</Badge> : key === "pro" ? <Badge tone="warn">{t("plans.popular")}</Badge> : p.available ? <Badge>{t("plans.availableNow")}</Badge> : <Badge tone="neutral">{t("plans.soonTag")}</Badge>}
            </div>
            <div className="plan-price"><b>{p.price ? rs(p.price) : t("plan.free")}</b>{p.price ? <small>{t("plan.perMonth")}</small> : null}</div>
            <ul className="plan-feats">
              {features(key, p, t).map((f, i) => <li key={i}><span className="tick"><Icon name="check" size={13} /></span>{f}</li>)}
            </ul>
            {isCurrent ? <Button variant="secondary" block disabled>{t("plans.currentPlan")}</Button>
              : <Button variant={p.available ? "primary" : "secondary"} block loading={busy === key} onClick={() => onPick(key)}>
                  {p.available ? t("plans.startFree") : t("plans.choose", { name: t(`plan.name.${key}`) })}
                </Button>}
          </Card>
        );
      })}
    </div>
  );
}

/** Full-screen "coming soon" message shown when a paid plan is tapped. */
export function SoonScreen({ plan, onBack, onFree, busy }) {
  const t = useT();
  const name = t(`plan.name.${plan}`);
  return (
    <div className="soon-screen" role="dialog" aria-modal="true" aria-label={t("plans.soonTitle")}>
      <div className="soon-card">
        <span className="soon-icon"><Icon name="star" size={34} /></span>
        <Badge tone="warn">{name}</Badge>
        <h1>{t("plans.soonTitle")}</h1>
        <p>{t("plans.soonBody", { name })}</p>
        <div className="soon-actions">
          {onFree && <Button size="lg" block loading={busy} onClick={onFree}>{t("plans.startFree")}</Button>}
          <Button size="lg" variant="secondary" block onClick={onBack}>{t("plans.back")}</Button>
        </div>
      </div>
    </div>
  );
}
