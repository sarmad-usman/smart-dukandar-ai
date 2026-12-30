import { useState } from "react";
import { Link } from "react-router-dom";
import { Button, Icon } from "../../ui";
import { useT } from "../../i18n";
import { install, snooze } from "../../pwa/install";
import { useOffer } from "./Install";
import "./core.css";

// Shown only after login. Phone browsers get a direct Install prompt (no QR). Large screens see the QR on the Install page.
export default function InstallPrompt() {
  const t = useT();
  const offer = useOffer(false);
  const [hidden, setHidden] = useState(false);
  if (hidden || !offer.show || offer.layout !== "phone") return null;
  const later = () => { snooze(); setHidden(true); };
  return (
    <div className="install-banner" role="dialog" aria-label={t("install.title")}>
      <span className="logo brand" style={{ padding: 0 }}><span className="logo"><Icon name="store" size={20} /></span></span>
      <div style={{ flex: 1, minWidth: 0 }}><b>{t("install.phoneTitle")}</b></div>
      {offer.canPrompt ? <Button size="sm" onClick={async () => { await install(); setHidden(true); }}>{t("install.button")}</Button> : <Link className="btn btn-primary btn-sm" to="/install" onClick={() => setHidden(true)}>{t("install.button")}</Link>}
      <Button size="sm" variant="ghost" icon="x" onClick={later} aria-label={t("common.later")} />
    </div>
  );
}
