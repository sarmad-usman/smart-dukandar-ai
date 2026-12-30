import { useState } from "react";
import { Button, Card, Field, Icon, Input, useToast } from "../../ui";
import { useT } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { api } from "../../lib/api";
import { rs, today } from "../../lib/format";

const KEY = () => `dukandar.startday.${today()}`;
const int = (v) => { const n = Number(String(v).replace(/,/g, "")); return Number.isFinite(n) ? Math.round(n) : NaN; };

/** A gentle, optional card shown on the dashboard until the day is started. "Not now" hides it for the rest of the day. */
export default function StartDay({ onDone }) {
  const t = useT();
  const toast = useToast();
  const p = useApi("/galla/start-prompt");
  const [hidden, setHidden] = useState(() => { try { return localStorage.getItem(KEY()) === "1"; } catch { return false; } });
  const [val, setVal] = useState("");
  const [busy, setBusy] = useState(false);
  const d = p.data;
  if (!d || d.opened || hidden) return null;
  const later = () => { try { localStorage.setItem(KEY(), "1"); } catch { /* private mode */ } setHidden(true); };
  async function start() {
    const v = val === "" ? (d.suggested ?? NaN) : int(val);
    if (!(v >= 0)) return toast.error(t("startday.bad"));
    setBusy(true);
    try {
      if (d.first_time) await api.post("/capital", { amount: v });      // the very first cash is also the shop's starting capital
      await api.post("/galla/open", { opening_cash: v }); toast.show(t("startday.done")); p.reload(); onDone?.(); }
    catch (e) { toast.error(e.message); } finally { setBusy(false); }
  }
  return (
    <Card className="startday">
      <span className="startday-ic"><Icon name="wallet" size={22} /></span>
      <div className="startday-body">
        <b>{t("startday.title")}</b>
        <span className="muted">{d.suggested != null ? t("startday.hintSuggested", { v: rs(d.suggested) }) : t("startday.hintFirst")}</span>
      </div>
      <Field label={t("startday.amount")}>{(x) => <Input {...x} inputMode="numeric" value={val} placeholder={d.suggested != null ? String(d.suggested) : ""} onChange={(e) => setVal(e.target.value)} />}</Field>
      <div className="row">
        <Button loading={busy} onClick={start}>{t("startday.start")}</Button>
        <Button variant="ghost" onClick={later}>{t("startday.later")}</Button>
      </div>
    </Card>
  );
}
