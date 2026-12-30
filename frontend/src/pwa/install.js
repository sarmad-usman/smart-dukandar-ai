// Install prompt logic. Pure browser APIs, no library, free.
// Rules: nothing is offered before login; nothing is offered inside the installed app;
// phones get a direct "Install" prompt (no QR); tablets and desktops get a QR for the phone plus an install button
// when the browser supports one (Chrome, Edge, Android). iPhone/iPad Safari has no install API, so it shows steps.
const SNOOZE_KEY = "dukandar.install.snoozeUntil";
const SNOOZE_DAYS = 14;

const FLAG = "dukandar.installed";
let deferred = null;
let checked = false;       // the async "already installed?" check has finished
let relatedFound = false;  // getInstalledRelatedApps found this app
const listeners = new Set();
const flag = () => { try { return localStorage.getItem(FLAG) === "1"; } catch { return false; } };
const setFlag = (v) => { try { v ? localStorage.setItem(FLAG, "1") : localStorage.removeItem(FLAG); } catch { /* ignore */ } };

export function initInstallCapture() {
  // The browser only offers an install prompt when the app is NOT installed, so receiving it
  // means the app was never installed here, or was uninstalled since: forget the old "installed" flag.
  window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); deferred = e; relatedFound = false; setFlag(false); try { localStorage.removeItem(SNOOZE_KEY); } catch { /* ignore */ } notify(); });
  window.addEventListener("appinstalled", () => { deferred = null; setFlag(true); snooze(3650); notify(); });
  const finish = () => { checked = true; notify(); };
  if (navigator.getInstalledRelatedApps) {
    navigator.getInstalledRelatedApps().then((apps) => { relatedFound = apps.length > 0; if (relatedFound) setFlag(true); }).catch(() => {}).finally(() => setTimeout(finish, 1200));
  } else setTimeout(finish, 1200); // give beforeinstallprompt a moment to arrive
}

/** "installed" (this app is on the device or we are inside it), "available" (can install now), "checking", or "unknown". */
export function installStatus() {
  if (isStandalone()) return "installed";
  if (deferred) return "available";
  if (relatedFound) return "installed";
  if (!checked) return "checking";
  return flag() ? "installed" : "unknown";
}

export const onInstallChange = (fn) => { listeners.add(fn); return () => listeners.delete(fn); };
const notify = () => listeners.forEach((fn) => fn());

export function isStandalone() {
  return window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
}
const isIOS = () => /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
// "Phone" = small touch screen. Tablets and desktops count as large screens and get the QR layout.
export const isPhone = () => window.matchMedia("(pointer: coarse)").matches && Math.min(screen.width, screen.height) < 600;

function snoozed() {
  try { return Date.now() < Number(localStorage.getItem(SNOOZE_KEY) || 0); } catch { return false; }
}
export function snooze(days = SNOOZE_DAYS) {
  try { localStorage.setItem(SNOOZE_KEY, String(Date.now() + days * 864e5)); } catch { /* ignore */ }
}

/** What to show right now. loggedIn must come from the session; before login this always returns {show:false}. */
export function installOffer({ loggedIn, ignoreSnooze = false }) {
  if (!loggedIn || isStandalone() || (!ignoreSnooze && snoozed())) return { show: false };
  if (!deferred && (relatedFound || flag())) return { show: false, installed: true };
  const canPrompt = deferred !== null;
  if (isPhone()) {
    if (isIOS()) return { show: true, layout: "phone", canPrompt: false, steps: "ios", qr: false };
    return canPrompt ? { show: true, layout: "phone", canPrompt: true, qr: false } : { show: false };
  }
  // tablet / desktop: QR to open the same site on a phone, plus a direct install when the browser allows it
  return { show: true, layout: "large", canPrompt, qr: true, qrUrl: location.origin + "/?source=qr", steps: canPrompt ? null : (isIOS() ? "ios" : "browser-menu") };
}

export async function install() {
  if (!deferred) return "unavailable";
  deferred.prompt();
  const { outcome } = await deferred.userChoice;
  deferred = null;
  if (outcome === "accepted") { setFlag(true); snooze(3650); } else snooze();
  notify();
  return outcome;
}
