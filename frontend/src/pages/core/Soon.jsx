import { EmptyState } from "../../ui";
import { useT } from "../../i18n";
export default function Soon() { const t = useT(); return <EmptyState icon="info" title={t("dash.soon")} />; }
