const SHELL_CACHE = "pt-shell-v1";
const SHELL_ASSETS = [
  "./",
  "./index.html",
  "./style.css",
  "./app.js",
  "./manifest.json",
  "./icon.svg"
];

self.addEventListener("install", event => {
  event.waitUntil(
    caches.open(SHELL_CACHE)
      .then(cache => cache.addAll(SHELL_ASSETS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(
        keys.filter(key => key !== SHELL_CACHE).map(key => caches.delete(key))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", event => {
  const req = event.request;
  if (req.method !== "GET") return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Never Service-Worker-cache dynamic analytics payloads;
  // app.js manages data.json via localStorage + meta.json build_id invalidation.
  if (url.pathname.endsWith("/data.json") || url.pathname.endsWith("/meta.json")) {
    return;
  }

  // Stale-while-revalidate for static app shell assets
  event.respondWith(
    caches.open(SHELL_CACHE).then(cache =>
      cache.match(req).then(cached => {
        const networkFetch = fetch(req)
          .then(res => {
            if (res && res.status === 200 && res.type === "basic") {
              cache.put(req, res.clone());
            }
            return res;
          })
          .catch(() => cached || cache.match(req, { ignoreSearch: true }));

        return cached || networkFetch;
      })
    )
  );
});
