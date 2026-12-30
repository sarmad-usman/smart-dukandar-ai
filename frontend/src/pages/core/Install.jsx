import { useEffect, useMemo, useState } from "react";
import qrcode from "qrcode-generator";
import { Button, Card, PageHeader, useToast, Icon } from "../../ui";
import { useT } from "../../i18n";
import { install, installOffer, installStatus, isStandalone, onInstallChange } from "../../pwa/install";
import "./core.css";

export function Qr({ url, size = 176 }) {
  const svg = useMemo(() => { const q = qrcode(0, "M"); q.addData(url); q.make(); return q.createSvgTag({ scalable: true, margin: 0 }); }, [url]);
  return <div className="qr" style={{ width: size, height: size }} role="img" aria-label="QR" dangerouslySetInnerHTML={{ __html: svg }} />;
}

export function useOffer(ignoreSnooze = true) {
  const [, force] = useState(0);
  useEffect(() => onInstallChange(() => force((n) => n + 1)), []);
  return installOffer({ loggedIn: true, ignoreSnooze });
}

export default function Install() {
  const t = useT();
  const toast = useToast();
  const offer = useOffer(true);
  const status = installStatus();
  if (status === "installed") return <div className="page"><PageHeader title={t("install.page")} /><Card><div className="row" style={{ gap: 12 }}><span className="badge"><Icon name="check" size={14} />{t("install.alreadyTitle")}</span></div><p className="muted" style={{ marginTop: 10 }}>{isStandalone() ? t("install.installed") : t("install.alreadyBody")}</p></Card></div>;
  if (status === "checking") return <div className="page"><PageHeader title={t("install.page")} /><Card><span className="spinner" /> <span className="muted">{t("common.loading")}</span></Card></div>;
  const url = offer.qrUrl || location.origin + "/?source=qr";
  async function go() { const r = await install(); if (r === "accepted") toast.show(t("install.accepted")); }
  const steps = offer.steps === "ios" ? t("install.ios") : t("install.menu");
  return (
    <div className="page">
      <PageHeader title={t("install.page")} subtitle={t("install.sameLogin")} />
      <div className="install-grid">
        <Card title={t("install.scan")} style={{ textAlign: "center" }}><div style={{ display: "flex", justifyContent: "center" }}><Qr url={url} /></div></Card>
        <Card title={t("install.thisDevice")}>
          <div className="stack">
            {offer.canPrompt ? <Button size="lg" icon="download" onClick={go}>{t("install.thisDevice")}</Button> : <p className="muted">{steps}</p>}
          </div>
        </Card>
      </div>
    </div>
  );
}
