import { useState } from "react";
import { Button, Card, Icon, useToast } from "../../ui";
import { useT } from "../../i18n";
import { api } from "../../lib/api";
import { logout } from "../../lib/session";

/** Shown instead of the app while the admin has started deleting this account: the owner can only download a copy of the data. */
export default function Deleting({ me }) {
  const t = useT();
  const toast = useToast();
  const [busy, setBusy] = useState("");
  const [done, setDone] = useState(!!me.export_downloaded);
  async function get(path, name, key) {
    setBusy(key);
    try { await api.download(path, name); setDone(true); } catch (e) { toast.error(e.message); } finally { setBusy(""); }
  }
  const date = String(me.delete_at || "").slice(0, 10);
  return (
    <div className="page" style={{ maxWidth: 560, margin: "48px auto", padding: 16 }}>
      <Card>
        <div className="stack">
          <div className="row" style={{ gap: 10 }}><Icon name="alert" /><h1 style={{ margin: 0, fontSize: 22 }}>{t("del.title")}</h1></div>
          <p>{t("del.body", { date })}</p>
          <p className="muted">{t("del.note")}</p>
          <Button icon="download" loading={busy === "zip"} onClick={() => get("/me/export", "smart-dukandar-data.zip", "zip")}>{t("del.zip")}</Button>
          <Button variant="secondary" icon="file" loading={busy === "pdf"} onClick={() => get("/me/export.pdf", "smart-dukandar-data.pdf", "pdf")}>{t("del.pdf")}</Button>
          {done && <div className="badge ok" role="status" style={{ whiteSpace: "normal", padding: "10px 14px" }}>{t("del.done")}</div>}
          <Button variant="ghost" icon="logout" onClick={() => logout()}>{t("auth.signOut")}</Button>
        </div>
      </Card>
    </div>
  );
}
