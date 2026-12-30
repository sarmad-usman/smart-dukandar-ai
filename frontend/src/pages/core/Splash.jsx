import { Icon } from "../../ui";
import { useT } from "../../i18n";
import "./core.css";

export default function Splash() {
  const t = useT();
  return (
    <div className="splash" role="status" aria-label={t("splash.loading")}>
      <div className="mark"><Icon name="store" size={52} /></div>
      <h1>{t("app.name")}</h1>
      <p>{t("app.tagline")}</p>
      <div className="bar" aria-hidden="true"><i /></div>
    </div>
  );
}
