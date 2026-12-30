import { createContext, useContext, useEffect, useMemo } from "react";

// Light theme only.
const Ctx = createContext({ mode: "light", resolved: "light", setMode: () => {} });
export function ThemeProvider({ children }) {
  useEffect(() => { document.documentElement.dataset.theme = "light"; }, []);
  const value = useMemo(() => ({ mode: "light", resolved: "light", setMode: () => {} }), []);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
export const useTheme = () => useContext(Ctx);
