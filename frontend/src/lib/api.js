import { API } from "./config";
import { getToken, logout } from "./session";
import { currentLang, fallbackText } from "./lang";

export class ApiError extends Error {
  constructor(message, status, code) { super(message); this.status = status; this.code = code; }
}

/** A fresh random key for one money action; the server records the action once per key. */
export const newKey = () => (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`);

async function request(method, path, body, opts = {}) {
  let r;
  try {
    r = await fetch(`${API}${path}`, {
      method,
      headers: { ...(body !== undefined && !(body instanceof FormData) ? { "Content-Type": "application/json" } : {}), Authorization: `Bearer ${getToken()}`, "X-Lang": currentLang(), ...(opts.key ? { "Idempotency-Key": opts.key } : {}) },
      body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("offline", 0);
  }
  if (r.status === 401) { logout(); throw new ApiError(fallbackText("expired"), 401); }
  if (r.status === 403) {
    const peek = await r.clone().json().catch(() => ({}));
    const code = peek?.detail?.code;
    if (code === "suspended" || code === "blocked" || code === "pending_approval") { logout(); throw new ApiError(peek.detail.message, 403, code); }
  }
  if (opts.blob) { if (!r.ok) throw new ApiError(fallbackText("download"), r.status); return r.blob(); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const d = data.detail;
    throw new ApiError(typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x.msg).join(", ") : d?.message || fallbackText("failed"), r.status, d && typeof d === "object" && !Array.isArray(d) ? d.code : undefined);
  }
  return data;
}

export const api = {
  get: (p) => request("GET", p),
  post: (p, b = {}, opts) => request("POST", p, b, opts),
  patch: (p, b = {}) => request("PATCH", p, b),
  delete: (p) => request("DELETE", p),
  upload: (p, form) => request("POST", p, form),
  /** Run one of the five whitelisted tools. */
  tool: (tool, args) => request("POST", "/tools/run", { tool, args }),
  async download(path, filename) {
    const blob = await request("GET", path, undefined, { blob: true });
    const url = URL.createObjectURL(blob);
    const a = Object.assign(document.createElement("a"), { href: url, download: filename });
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  },
};
