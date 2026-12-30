import { createContext, useCallback, useContext, useEffect, useId, useMemo, useRef, useState } from "react";
import { useT } from "../i18n";
import { initials } from "../lib/format";
import "./ui.css";

const PATHS = {
  dashboard: "M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z",
  mic: "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM19 11a7 7 0 0 1-14 0M12 18v3",
  book: "M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2zM4 19V5",
  box: "M21 8l-9-5-9 5v8l9 5 9-5zM3 8l9 5 9-5M12 13v8",
  truck: "M1 6h13v10H1zM14 9h4l3 3v4h-7zM6 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM17 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
  wallet: "M3 7h16a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM3 7l2-3h12M16 13h2",
  dollar: "M12 2v20M17 6H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6",
  trend: "M3 17l6-6 4 4 8-8M15 7h6v6",
  chart: "M4 20V10M10 20V4M16 20v-8M22 20H2",
  shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z",
  user: "M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",
  star: "M12 2l3 7h7l-5.5 4.5L18 21l-6-4-6 4 1.5-7.5L2 9h7z",
  download: "M12 3v12M7 10l5 5 5-5M5 21h14",
  gear: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z",
  bell: "M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0",
  globe: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18",
  sun: "M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4",
  moon: "M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z",
  check: "M5 12l5 5 9-10",
  x: "M6 6l12 12M18 6L6 18",
  plus: "M12 5v14M5 12h14",
  minus: "M5 12h14",
  search: "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3",
  chevR: "M9 6l6 6-6 6", chevL: "M15 18l-6-6 6-6", chevD: "M6 9l6 6 6-6",
  menu: "M4 6h16M4 12h16M4 18h16",
  eye: "M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  eyeOff: "M17.9 17.9A10.9 10.9 0 0 1 12 19c-7 0-11-7-11-7a19.8 19.8 0 0 1 5.1-5.9M9.9 4.2A10.7 10.7 0 0 1 12 4c7 0 11 7 11 7a19.9 19.9 0 0 1-3.2 4.2M1 1l22 22",
  logout: "M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9",
  alert: "M12 9v4M12 17h.01M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z",
  edit: "M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z",
  trash: "M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6",
  phone: "M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z",
  camera: "M4 8a2 2 0 0 1 2-2h2l1.5-2h5L16 6h2a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2zM12 17a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",
  share: "M4 12v8h16v-8M16 6l-4-4-4 4M12 2v13",
  refresh: "M3 12a9 9 0 0 1 15-6.7L21 8M21 3v5h-5M21 12a9 9 0 0 1-15 6.7L3 16M3 21v-5h5",
  info: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 16v-4M12 8h.01",
  lock: "M5 11h14v10H5zM8 11V7a4 4 0 0 1 8 0v4",
  store: "M3 9l1.5-5h15L21 9M3 9h18M3 9v11h18V9M9 20v-6h6v6",
  file: "M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9zM14 3v6h6",
  undo: "M3 7v6h6M3 13a9 9 0 1 0 3-7",
  filter: "M3 5h18l-7 8v6l-4 2v-8z",
  mail: "M3 5h18v14H3zM3 7l9 7 9-7",
  back: "M15 18l-6-6 6-6",
  send: "M22 2L11 13M22 2l-7 20-4-9-9-4z",
};
export function Icon({ name, size = 20, ...rest }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...rest}>
      <path d={PATHS[name] || PATHS.info} />
    </svg>
  );
}

export function Button({ variant = "primary", size, block, loading, icon, children, className = "", disabled, ...rest }) {
  const cls = ["btn", `btn-${variant}`, size && `btn-${size}`, block && "btn-block", !children && icon && "btn-icon", className].filter(Boolean).join(" ");
  return (
    <button className={cls} disabled={disabled || loading} aria-busy={loading || undefined} {...rest}>
      {loading ? <span className="spinner" /> : icon ? <Icon name={icon} size={18} /> : null}
      {children}
    </button>
  );
}

export function Card({ title, action, children, className = "", hoverable, style, ...rest }) {
  return (
    <section className={`card ${hoverable ? "hoverable" : ""} ${className}`} style={style} {...rest}>
      {(title || action) && <div className="card-head">{title && <h3>{title}</h3>}{action}</div>}
      {children}
    </section>
  );
}

export const Badge = ({ tone = "", children }) => <span className={`badge ${tone}`}>{children}</span>;
export const Avatar = ({ name, size = 40 }) => <span className="avatar" style={{ width: size, height: size, fontSize: size * 0.38 }}>{initials(name)}</span>;

export function Stat({ label, value, delta, tone, hint }) {
  return (
    <div className="stat">
      <span className="label">{label}</span>
      <span className="value">{value}</span>
      {delta != null && <span className="delta" style={{ color: tone === "bad" ? "var(--danger)" : "var(--primary)" }}>{delta}</span>}
      {hint && <span className="muted" style={{ fontSize: 13 }}>{hint}</span>}
    </div>
  );
}

export function Field({ label, error, hint, children, id }) {
  const auto = useId();
  const fid = id || auto;
  const child = typeof children === "function" ? children({ id: fid, "aria-invalid": !!error || undefined, "aria-describedby": error ? `${fid}-e` : hint ? `${fid}-h` : undefined }) : children;
  return (
    <div className="field">
      {label && <label htmlFor={fid}>{label}</label>}
      {child}
      {error ? <span className="err" id={`${fid}-e`} role="alert">{error}</span> : hint ? <span className="hint" id={`${fid}-h`}>{hint}</span> : null}
    </div>
  );
}
export const Input = ({ className = "", onFocus, inputMode, ...p }) => {
  const numeric = inputMode === "numeric" || inputMode === "decimal";
  return <input className={`input ${className}`} inputMode={inputMode} onFocus={(e) => { if (numeric) e.target.select(); onFocus?.(e); }} {...p} />;
};
export const Textarea = ({ className = "", ...p }) => <textarea className={`input ${className}`} {...p} />;

export function PasswordInput(props) {
  const t = useT();
  const [show, setShow] = useState(false);
  return (
    <div className="input-wrap">
      <Input {...props} type={show ? "text" : "password"} />
      <button type="button" className="btn btn-ghost btn-sm btn-icon adorn" onClick={() => setShow((s) => !s)} aria-label={show ? t("auth.hidePassword") : t("auth.showPassword")}>
        <Icon name={show ? "eyeOff" : "eye"} size={18} />
      </button>
    </div>
  );
}

export function Toggle({ checked, onChange, label, disabled }) {
  return <button type="button" role="switch" className="toggle" aria-checked={!!checked} aria-label={label} disabled={disabled} onClick={() => onChange?.(!checked)} />;
}

export function Segmented({ value, onChange, options, label }) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map((o) => <button type="button" key={o.value} aria-pressed={value === o.value} onClick={() => onChange(o.value)}>{o.label}</button>)}
    </div>
  );
}

export function SettingRow({ title, desc, children }) {
  return <div className="setting"><div style={{ minWidth: 0 }}><div style={{ fontWeight: 600 }}>{title}</div>{desc && <div className="desc">{desc}</div>}</div>{children}</div>;
}

export function Sheet({ open, onClose, title, children, footer }) {
  const t = useT();
  const ref = useRef(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;          // pages pass a new onClose on every render; it must not re-run the focus effect below
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement;
    const onKey = (e) => { if (e.key === "Escape") closeRef.current?.(); };
    document.addEventListener("keydown", onKey);
    ref.current?.focus();
    document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("keydown", onKey); document.body.style.overflow = ""; prev?.focus?.(); };
  }, [open]);
  if (!open) return null;
  return (
    <div className="overlay" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose?.(); }}>
      <div className="sheet" role="dialog" aria-modal="true" aria-label={title} tabIndex={-1} ref={ref}>
        <div className="sheet-handle" />
        <div className="row between" style={{ marginBottom: 16, flexWrap: "nowrap" }}>
          <h2>{title}</h2>
          <Button variant="ghost" size="sm" icon="x" onClick={onClose} aria-label={t("common.close")} />
        </div>
        {children}
        {footer && <div className="row" style={{ marginTop: 20, justifyContent: "flex-end" }}>{footer}</div>}
      </div>
    </div>
  );
}

const ToastCtx = createContext(() => {});
export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((message, tone = "") => {
    const id = Math.random().toString(36).slice(2);
    setItems((l) => [...l, { id, message, tone }]);
    setTimeout(() => setItems((l) => l.filter((x) => x.id !== id)), 3500);
  }, []);
  const value = useMemo(() => ({ show: push, error: (m) => push(m, "error") }), [push]);
  return (
    <ToastCtx.Provider value={value}>
      {children}
      <div className="toasts" aria-live="polite">{items.map((i) => <div key={i.id} className={`toast ${i.tone}`}>{i.message}</div>)}</div>
    </ToastCtx.Provider>
  );
}
export const useToast = () => useContext(ToastCtx);

export const Skeleton = ({ w = "100%", h = 16, style }) => <div className="skeleton" style={{ width: w, height: h, ...style }} aria-hidden="true" />;

export function EmptyState({ icon = "info", title, children, action }) {
  return <div className="empty"><div className="ico"><Icon name={icon} size={26} /></div><div style={{ fontWeight: 600, color: "var(--text)" }}>{title}</div>{children && <div>{children}</div>}{action}</div>;
}

export function ErrorState({ error, onRetry }) {
  const t = useT();
  return (
    <EmptyState icon="alert" title={error?.status === 0 ? t("common.offline") : t("common.error")} action={onRetry && <Button variant="secondary" size="sm" onClick={onRetry}>{t("common.retry")}</Button>}>
      {error?.status !== 0 && error?.message}
    </EmptyState>
  );
}

export function PageHeader({ title, subtitle, actions }) {
  return <div className="page-head"><div><h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>{actions && <div className="row">{actions}</div>}</div>;
}
