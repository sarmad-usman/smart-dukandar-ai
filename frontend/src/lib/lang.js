// The language the person chose (kept by the i18n provider under this key). Sent to the API as X-Lang so that
// server messages come back in the same language as the screen.
export const currentLang = () => {
  try { const l = localStorage.getItem("dukandar.lang"); return l === "ur" || l === "roman" ? l : "en"; } catch { return "en"; }
};

// Fallback texts for errors that have no message from the server (the i18n provider is not available here).
const FALLBACK = {
  expired: { en: "Session expired", ur: "سیشن ختم ہو گیا", roman: "Session khatam ho gaya" },
  download: { en: "Download failed", ur: "ڈاؤن لوڈ نہیں ہو سکا", roman: "Download nahi ho saka" },
  failed: { en: "Request failed", ur: "درخواست ناکام رہی", roman: "Request nakam rahi" },
};
export const fallbackText = (k) => FALLBACK[k][currentLang()];
