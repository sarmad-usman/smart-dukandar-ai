import { Icon } from "../../ui";
import { useI18n, useT, LANGS } from "../../i18n";
import "./core.css";

/* Plain-language terms and privacy notice. The text is in English on purpose (a legal text should have one authoritative
   wording); each page opens with a short summary in the reader's language. Review both with a lawyer before real customers
   sign up: they describe what this software does, they are not legal advice. */
const TERMS = [
  ["Who this is for", "Smart Dukandar AI is a shop management tool for small retailers. You must be the owner of the shop or authorised by the owner to use it."],
  ["Your account", "Keep your password private. You are responsible for what happens under your account. Tell us at once if you think someone else has access; you can also use Sign out everywhere in Settings."],
  ["Your data", "The sales, stock, customers and ledgers you enter belong to you. You can download all of it at any time and delete your account from Settings, which removes your records."],
  ["AI features", "Voice and text entry use an AI service to turn what you say into a sale. It can make mistakes. Always check the preview before you confirm a sale. Forecasts and risk scores are estimates, not guarantees."],
  ["Plans and limits", "Each plan has a monthly limit for voice entries. Typed entries and manual sales are not limited. Paid plans, when they open, are billed as shown on the Plan page."],
  ["Acceptable use", "Do not try to break, overload or copy the service, and do not enter data you have no right to use."],
  ["No warranty", "The service is provided as it is. We work to keep it running and your data safe, but we cannot promise it will never be interrupted or free of errors. Keep your own backup of anything critical."],
  ["Changes", "We may update these terms. Important changes will be shown in the app, and the version you accepted is recorded with your account."],
];
const PRIVACY = [
  ["What we store", "Your shop name, your name, phone number, e-mail, city, a salted hash of your password, and the records you enter: items, sales, customers and their phone numbers, credit ledger, expenses and cash. We also keep the time and device of recent sign-ins so you can spot a stranger."],
  ["What we do not store", "We do not store voice recordings. Audio is sent to the speech service, turned into text, and discarded."],
  ["Who else sees data", "To understand a voice or typed sentence, the text (and the audio for voice) is sent to an AI provider, together with your item and customer names so they are spelled correctly. Free AI services may use submitted content to improve their products, so avoid saying sensitive personal details. E-mails are sent through a mail provider. We do not sell your data and do not show advertising."],
  ["Your choices", "You can correct your details in Profile, download everything as CSV files, change your e-mail, sign out of every device, and delete your account and all of its records from Settings, Security and data."],
  ["How long we keep it", "Business records stay until you delete them or your account. Technical records are removed automatically: usage logs after about 13 months, sign-in history after 6 months."],
  ["Security", "Passwords are hashed, every request is checked against your login, each shop can only see its own data, and connections use HTTPS."],
  ["Contact", "Use Help and support inside the app to reach us."],
];

function Doc({ title, summaryKey, rows }) {
  const t = useT();
  const { lang, setLang } = useI18n();
  return (
    <div className="solo">
      <div className="solo-card" style={{ maxWidth: 720, textAlign: "start" }}>
        <div className="auth-tools">
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => (window.history.length > 1 ? window.history.back() : (window.location.href = "/login"))}><Icon name="chevL" size={16} />{t("legal.back")}</button>
          <select className="select" value={lang} onChange={(e) => setLang(e.target.value)} aria-label={t("top.language")}>{LANGS.map((l) => <option key={l} value={l}>{t(`lang.${l}`)}</option>)}</select>
        </div>
        <h1 style={{ marginTop: 8 }}>{title}</h1>
        <p className="muted">{t(summaryKey)}</p>
        <div className="stack" dir="ltr" style={{ gap: 14, textAlign: "left" }}>
          {rows.map(([h, b]) => <section key={h}><h3 style={{ margin: "0 0 4px" }}>{h}</h3><p style={{ margin: 0 }}>{b}</p></section>)}
        </div>
        <p className="muted" style={{ fontSize: 13 }}>{t("legal.note")}</p>
        <p className="auth-credit" dir="ltr">© 2026 Smart Dukandar AI · By M. Sarmad Usman</p>
      </div>
    </div>
  );
}
export const Terms = () => { const t = useT(); return <Doc title={t("legal.terms")} summaryKey="legal.termsSummary" rows={TERMS} />; };
export const Privacy = () => { const t = useT(); return <Doc title={t("legal.privacy")} summaryKey="legal.privacySummary" rows={PRIVACY} />; };
