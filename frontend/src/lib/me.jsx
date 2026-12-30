import { createContext, useContext, useMemo } from "react";
import { useApi } from "./useApi";

const Ctx = createContext({ data: null, reload: () => {} });
export function MeProvider({ children }) {
  const { data, reload, error } = useApi("/me");
  const value = useMemo(() => ({ data, error, reload }), [data, error, reload]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
export const useMe = () => useContext(Ctx);
