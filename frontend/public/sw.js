/* Service worker: app shell only. Never caches the API or anything with a login token. */
const VERSION = "v2";
const SHELL = `dukandar-shell-${VERSION}`;
const ASSETS = `dukandar-assets-${VERSION}`;
const SHELL_FILES = ["/", "/offline.html", "/manifest.webmanifest", "/icons/icon-192.png", "/icons/icon-512.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(SHELL).then((c) => c.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => ![SHELL, ASSETS].includes(k)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin) return;          // other sites: browser default
  if (url.pathname.startsWith("/api/") || req.headers.has("authorization")) return;  // data is always live
  if (req.mode === "navigate") {                                                      // pages: network first, offline page as fallback
    e.respondWith(fetch(req).catch(() => caches.match("/").then((r) => r || caches.match("/offline.html"))));
    return;
  }
  e.respondWith(                                                                      // built files and images: cache first
    caches.match(req).then((hit) => hit || fetch(req).then((res) => {
      if (res.ok) { const copy = res.clone(); caches.open(ASSETS).then((c) => c.put(req, copy)); }
      return res;
    }))
  );
});

self.addEventListener("message", (e) => { if (e.data === "skipWaiting") self.skipWaiting(); });
