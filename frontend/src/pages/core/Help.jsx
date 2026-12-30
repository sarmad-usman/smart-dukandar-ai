import { useState } from "react";
import { Button, Card, Field, PageHeader, Segmented, useToast } from "../../ui";
import { useT } from "../../i18n";
import { api } from "../../lib/api";
import { Link, useLocation } from "react-router-dom";
import "./core.css";

const FAQ = ["voice", "mistake", "limit", "offline", "udhaar", "backup", "forgot"];
export const APP_VERSION = "1.1.0";

export default function Help() {
  const t = useT();
  const toast = useToast();
  const loc = useLocation();
  const [kind, setKind] = useState("problem");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [open, setOpen] = useState(null);
  async function send(e) {
    e.preventDefault(); setErr("");
    if (msg.trim().length < 5) return setErr(t("help.tooShort"));
    setBusy(true);
    try { await api.post("/feedback", { message: msg.trim(), kind, page: loc.state?.from || "" }); setMsg(""); toast.show(t("help.thanks")); }
    catch (x) { setErr(x.status === 429 ? t("help.limit") : x.message); } finally { setBusy(false); }
  }
  return (
    <div className="page" style={{ maxWidth: 820 }}>
      <PageHeader title={t("help.title")} subtitle={t("help.sub")} />
      <div className="stack">
        <Card title={t("help.faq")}>
          <div className="stack" style={{ gap: 0 }}>
            {FAQ.map((k) => (
              <div key={k} style={{ borderBottom: "1px solid var(--border)" }}>
                <button type="button" className="faq-q" aria-expanded={open === k} onClick={() => setOpen(open === k ? null : k)}>{t(`help.q.${k}`)}</button>
                {open === k && <p className="muted" style={{ margin: "0 0 12px" }}>{t(`help.a.${k}`)}</p>}
              </div>
            ))}
          </div>
        </Card>
        <Card title={t("help.write")}>
          <form className="stack" onSubmit={send}>
            <Segmented label={t("help.kind")} value={kind} onChange={setKind} options={[{ value: "problem", label: t("help.problem") }, { value: "idea", label: t("help.idea") }, { value: "other", label: t("help.other") }]} />
            <Field label={t("help.message")} error={err}>{(p) => <textarea {...p} className="input" rows={4} maxLength={1000} value={msg} onChange={(e) => setMsg(e.target.value)} style={{ resize: "vertical", height: "auto" }} />}</Field>
            <div><Button type="submit" loading={busy} icon="mail">{t("help.send")}</Button></div>
          </form>
        </Card>
        <Card title={t("help.about")}>
          <div className="row" style={{ gap: 18, flexWrap: "wrap" }}>
            <span className="muted">{t("settings.version")}: <b dir="ltr">{APP_VERSION}</b></span>
            <Link className="link-quiet" to="/terms">{t("legal.terms")}</Link>
            <Link className="link-quiet" to="/privacy">{t("legal.privacy")}</Link>
            <Link className="link-quiet" to="/security">{t("sec.title")}</Link>
          </div>
        </Card>
      </div>
    </div>
  );
}
