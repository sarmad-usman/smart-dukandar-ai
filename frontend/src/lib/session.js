// Persistent login shared by the browser tab and the installed app (same storage on Android and desktop;
// iPhone keeps Safari and the home-screen app separate, so a second login is needed there).
import { API } from "./config";
import { currentLang, fallbackText } from "./lang";

const KEY = "dukandar.session";
const channel = typeof BroadcastChannel !== "undefined" ? new BroadcastChannel("dukandar-auth") : null;
const subs = new Set();

const read = () => { try { return JSON.parse(localStorage.getItem(KEY) || "null"); } catch { return null; } };
const write = (s) => { try { s ? localStorage.setItem(KEY, JSON.stringify(s)) : localStorage.removeItem(KEY); } catch { /* private mode */ } emit(); };
const emit = () => subs.forEach((f) => f());

export const getToken = () => read()?.token ?? null;
export const isLoggedIn = () => !!getToken();
export const subscribe = (f) => { subs.add(f); return () => subs.delete(f); };

export async function post(path, body, token) {
  const r = await fetch(`${API}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Lang": currentLang(), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const d = data.detail;
    const text = typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x?.msg).filter(Boolean).join(", ") : d?.message;
    const e = new Error(text || fallbackText("failed"));
    e.status = r.status; e.field = d && !Array.isArray(d) && typeof d === "object" ? d.field : undefined;
    e.code = d && !Array.isArray(d) && typeof d === "object" ? d.code : undefined;
    throw e;
  }
  return data;
}

export async function login(loginId, password, remember = true) {
  const d = await post("/auth/login", { login_id: loginId, password, remember });
  write({ token: d.token, shop: d.shop, remember });
  channel?.postMessage("login");
  return d;
}

export async function signup(form, remember = true) {
  const d = await post("/auth/signup", form);
  if (d.pending) return d;          // the shop must be approved first: no session yet
  write({ token: d.token, shop: form.shop_name, remember });
  channel?.postMessage("login");
  return d;
}

/** Called once at app start (during the 2 s splash): refreshes a valid session. Returns true when signed in. */
export async function restore() {
  const s = read();
  if (!s) return false;
  try {
    const d = await post("/auth/refresh", null, s.token);
    write({ ...s, token: d.token, shop: d.shop });
    return true;
  } catch (e) {
    if (e.status === 401 || e.status === 403) { write(null); return false; }
    return true;   // offline or server asleep: keep the session, the app opens and retries later
  }
}

/** After a password change or "sign out everywhere" the server hands this device a fresh token. */
export function setToken(token) { const s = read(); if (s && token) write({ ...s, token }); }

export function logout() { write(null); channel?.postMessage("logout"); }

if (typeof window !== "undefined") {
  channel?.addEventListener("message", () => emit());
  window.addEventListener("storage", (e) => { if (e.key === KEY) emit(); });
}
