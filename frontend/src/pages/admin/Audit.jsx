import { Card, EmptyState, ErrorState, PageHeader, Skeleton } from "../../ui";
import { useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { when } from "./common";

export default function Audit() {
  const t = useT();
  const a = useApi("/admin/audit");
  const label = (k) => { const key = `adm.act.${k}`; const v = t(key); return v === key ? k : v; };
  return (
    <div className="page">
      <PageHeader title={t("adm.audit.title")} subtitle={t("adm.audit.sub")} />
      {a.error && !a.data ? <ErrorState error={a.error} onRetry={a.reload} /> : !a.data ? <Skeleton h={160} />
        : a.data.length === 0 ? <EmptyState icon="file" title={t("adm.audit.none")} />
        : <Card style={{ padding: 0 }}><div className="scroll-x"><table className="table" style={{ width: "100%" }}>
          <thead><tr><th>{t("adm.audit.when")}</th><th>{t("adm.audit.what")}</th><th>{t("adm.audit.shop")}</th><th>{t("adm.audit.detail")}</th></tr></thead>
          <tbody>{a.data.map((x) => <tr key={x.id}><td dir="ltr">{when(x.created_at)}</td><td>{label(x.action)}</td><td>{x.shop_name}</td><td className="muted">{x.detail}</td></tr>)}</tbody>
        </table></div></Card>}
    </div>
  );
}
