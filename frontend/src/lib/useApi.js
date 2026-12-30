import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";

/** GET a path; returns { data, error, loading, reload }. Pass null to skip. */
export function useApi(path, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: !!path });
  const alive = useRef(true);
  const load = useCallback(async () => {
    if (!path) return;
    setState((s) => ({ ...s, loading: true, error: null }));
    try { const data = await api.get(path); if (alive.current) setState({ data, error: null, loading: false }); }
    catch (error) { if (alive.current) setState((s) => ({ data: s.data, error, loading: false })); }
  }, [path, ...deps]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { alive.current = true; load(); return () => { alive.current = false; }; }, [load]);
  return { ...state, reload: load };
}
