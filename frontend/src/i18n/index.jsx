import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

const files = import.meta.glob("./locales/*/*.json", { eager: true, import: "default" });
const DICT = { en: {}, ur: {}, roman: {} };
for (const [path, data] of Object.entries(files)) {
  const lang = path.split("/")[2];
  Object.assign(DICT[lang], data);
}

export const LANGS = ["en", "ur", "roman"];
const KEY = "dukandar.lang";
const Ctx = createContext(null);

export function LanguageProvider({ children }) {
  const [lang, setLangState] = useState(() => { try { const l = localStorage.getItem(KEY); return LANGS.includes(l) ? l : "en"; } catch { return "en"; } });
  useEffect(() => {
    document.documentElement.lang = lang === "ur" ? "ur" : "en";
    document.documentElement.dir = lang === "ur" ? "rtl" : "ltr";
  }, [lang]);
  const setLang = useCallback((l) => { try { localStorage.setItem(KEY, l); } catch { /* ignore */ } setLangState(l); }, []);
  const t = useCallback((key, vars) => {
    let s = DICT[lang][key] ?? DICT.en[key] ?? key;
    if (vars) for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, v);
    return s;
  }, [lang]);
  const value = useMemo(() => ({ lang, setLang, t, dir: lang === "ur" ? "rtl" : "ltr" }), [lang, setLang, t]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const useI18n = () => useContext(Ctx);
export const useT = () => useContext(Ctx).t;
