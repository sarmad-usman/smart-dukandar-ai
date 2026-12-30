import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Button, Card, PageHeader, Segmented, SettingRow, Toggle, useToast, Icon } from "../../ui";
import { useI18n, useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { api } from "../../lib/api";
import { logout } from "../../lib/session";

const TABLES = ["customers", "inventory", "sales", "expenses"];
export default function Settings() {
  const t = useT();
  const toast = useToast();
  const { lang, setLang } = useI18n();
  const [calm, setCalm] = useState(() => { try { return localStorage.getItem("dukandar.calm") === "1"; } catch { return false; } });
  const [info, setInfo] = useState(false);
  const models = useApi(info ? "/ml/models" : null);
  useEffect(() => { document.documentElement.classList.toggle("calm", calm); try { localStorage.setItem("dukandar.calm", calm ? "1" : "0"); } catch { /* ignore */ } }, [calm]);
  async function exp(tbl) { try { await api.download(`/export/${tbl}.csv`, `${tbl}.csv`); } catch { toast.error(t("settings.exportFail")); } }
  return (
    <div className="page" style={{ maxWidth: 1180 }}>
      <PageHeader title={t("settings.title")} subtitle={t("settings.sub")} />
      <div className="settings-grid">
      <div className="stack">
      <Card title={t("settings.language")}>
        <SettingRow title={t("settings.language")} desc={t("settings.languageDesc")}>
          <Segmented label={t("settings.language")} value={lang} onChange={setLang} options={[{ value: "en", label: "English" }, { value: "ur", label: "اردو" }, { value: "roman", label: "Roman Urdu" }]} />
        </SettingRow>
      </Card>
      <Card title={t("settings.appearance")}>
        <SettingRow title={t("settings.reduceMotion")} desc={t("settings.reduceMotionDesc")}><Toggle checked={calm} onChange={setCalm} label={t("settings.reduceMotion")} /></SettingRow>
      </Card>
      <Card title={t("settings.about")}>
        <SettingRow title={t("settings.version")}><span className="muted">1.1.0</span></SettingRow>
        <SettingRow title={t("legal.terms")}><Link className="btn btn-ghost btn-sm" to="/terms">{t("settings.open")}</Link></SettingRow>
        <SettingRow title={t("legal.privacy")}><Link className="btn btn-ghost btn-sm" to="/privacy">{t("settings.open")}</Link></SettingRow>
        <SettingRow title={t("settings.developer")}><span className="muted" dir="ltr">M. Sarmad Usman</span></SettingRow>
        <SettingRow title={t("settings.models")}><Button variant="ghost" size="sm" onClick={() => setInfo(!info)}>{info ? t("settings.modelsHide") : t("settings.models")}</Button></SettingRow>
        {info && <pre className="muted" style={{ fontSize: 12, whiteSpace: "pre-wrap", margin: 0 }}>{models.loading ? t("common.loading") : JSON.stringify(models.data, null, 1)}</pre>}
      </Card>
      </div>
      <div className="stack">
      <Card title={t("settings.account")}>
        <SettingRow title={t("settings.profile")}><Link className="btn btn-secondary btn-sm" to="/profile">{t("settings.open")}</Link></SettingRow>
        <SettingRow title={t("settings.plan")}><Link className="btn btn-secondary btn-sm" to="/plan">{t("settings.open")}</Link></SettingRow>
        <SettingRow title={t("settings.install")} desc={t("settings.installDesc")}><Link className="btn btn-secondary btn-sm" to="/install">{t("nav.install")}</Link></SettingRow>
        <SettingRow title={t("sec.title")} desc={t("sec.settingsDesc")}><Link className="btn btn-secondary btn-sm" to="/security">{t("settings.open")}</Link></SettingRow>
        <SettingRow title={t("help.title")} desc={t("help.settingsDesc")}><Link className="btn btn-secondary btn-sm" to="/help">{t("settings.open")}</Link></SettingRow>
        <SettingRow title={t("settings.signOut")}><Button variant="danger" size="sm" icon="logout" onClick={() => logout()}>{t("settings.signOut")}</Button></SettingRow>
      </Card>
      <Card title={t("settings.data")}>
        <SettingRow title={t("settings.export")} desc={t("settings.exportDesc")}>
          <div className="row">{TABLES.map((x) => <Button key={x} variant="secondary" size="sm" icon="download" onClick={() => exp(x)}>{t(`settings.table.${x}`)}</Button>)}</div>
        </SettingRow>
      </Card>
      </div>
      </div>
    </div>
  );
}
