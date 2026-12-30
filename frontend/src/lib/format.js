import { currentLang } from "./lang";
export const rs = (n) => `Rs. ${Math.round(Number(n) || 0).toLocaleString("en-PK")}`;
export const num = (n) => Math.round(Number(n) || 0).toLocaleString("en-PK");
export const pct = (n, d = 0) => `${(Number(n) || 0).toFixed(d)}%`;
export const today = () => new Date().toISOString().slice(0, 10);
export function dayLabel(iso, locale = currentLang()) {
  const d = new Date(iso);
  return d.toLocaleDateString(locale === "ur" ? "ur-PK" : "en-GB", { day: "2-digit", month: "short" });
}
export function timeLabel(iso) {
  return new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
}
export const initials = (name = "") => name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("") || "?";
