import { useEffect, useState } from "react";
import { Badge, Card, ErrorState, Skeleton } from "../../ui";
import { useI18n, useT } from "../../i18n";
import { api } from "../../lib/api";
import "./dashboard.css";

const REASONS = {
  "Limit lagbhag poori ho chuki hai": 0, "Ab tak aadha se kam udhaar wapas kiya": 1, "Hisab theek chal raha hai": 2,
  "Din ka pattern aam dino se alag hai": 3, "Aaj ki sale normal se bohat kam": 4, "Is din returns bohat zyada hue": 5,
  "Kharcha aam sale ke muqable bohat zyada": 6, "Aksar aur zyada kharidta hai": 7, "Baqaidgi se kharidta hai": 8,
  "Pehli kharidari 30 din ke andar": 9, "Kam kharidari, haal hi mein": 10, "Abhi tak koi kharidari nahi": 11,
};
/** Backend explanations are Roman Urdu; map the known ones to the chosen language, keep unknown text as is. */
export function useReason() {
  const t = useT();
  return (s) => {
    if (!s) return "";
    if (s in REASONS) return t(`reason.${REASONS[s]}`);
    if (s.startsWith("Aaj ki sale normal se") && s.includes("zyada")) return t("reason.12");
    if (s.startsWith("Ek bill normal se")) return t("reason.13");
    return s;
  };
}

export function useLocaleDay() {
  const { lang } = useI18n();
  return (iso) => new Date(iso).toLocaleDateString(lang === "ur" ? "ur-PK" : "en-GB", { day: "2-digit", month: "short" });
}

/** Shared GET with loading/error, retry. */
export function useGet(path) {
  const [s, set] = useState({ data: null, error: null, loading: true });
  const [n, setN] = useState(0);
  useEffect(() => {
    let live = true;
    set((x) => ({ ...x, loading: true, error: null }));
    api.get(path).then((data) => live && set({ data, error: null, loading: false })).catch((error) => live && set({ data: null, error, loading: false }));
    return () => { live = false; };
  }, [path, n]);
  return { ...s, reload: () => setN((v) => v + 1) };
}

/** Per-item 7-day demand forecast + days of stock left, for all items (parallel, cached per page load). */
let cache = null;
export function useItemForecasts() {
  const [s, set] = useState({ rows: cache, loading: !cache, error: null });
  const [n, setN] = useState(0);
  useEffect(() => {
    if (cache && n === 0) return;
    let live = true;
    set((x) => ({ ...x, loading: true, error: null }));
    (async () => {
      const inv = await api.get("/inventory");
      const rows = await Promise.all(inv.map(async (i) => {
        try {
          const f = await api.get(`/insights/forecast?item=${encodeURIComponent(i.name)}`);
          const perDay = f.expected_7d / 7;
          return { item: i.name, stock: i.stock, expected_7d: f.expected_7d, days_left: perDay ? Math.round((i.stock / perDay) * 10) / 10 : null, method: f.method };
        } catch { return null; }
      }));
      cache = rows.filter(Boolean);
      if (live) set({ rows: cache, loading: false, error: null });
    })().catch((error) => live && set({ rows: null, loading: false, error }));
    return () => { live = false; };
  }, [n]);
  return { ...s, reload: () => { cache = null; setN((v) => v + 1); } };
}

/** Card with a small neutral "AI" badge + model name. */
export function MlCard({ title, model, action, state, children, className = "", delay = 0, empty }) {
  const t = useT();
  const loading = state?.loading;
  return (
    <Card className={`mlcard ${className}`} style={{ animationDelay: `${delay}ms` }}>
      <div className="card-head">
        <h3>{title}</h3>
        <div className="row" style={{ gap: 8 }}>{model && <Badge tone="neutral"><b>{t("model.badge")}</b> · {model}</Badge>}{action}</div>
      </div>
      {loading ? <div className="stack"><Skeleton h={18} w="60%" /><Skeleton h={120} /></div>
        : state?.error ? <ErrorState error={state.error} onRetry={state.reload} />
        : empty ? <div className="muted" style={{ padding: "16px 0" }}>{empty}</div> : children}
    </Card>
  );
}

export const modelName = (method) => ({
  random_forest: "Random Forest", isolation_forest: "Isolation Forest", kmeans: "KMeans", rules: "KMeans", ridge: "Ridge",
  ridge_demand_model: "Ridge", "ridge_items+total_blend": "Ridge", items_moving_average: "Moving average", moving_average: "Moving average",
}[method] || String(method || "").replace(/_/g, " "));
