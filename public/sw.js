const SHELL_CACHE = "pt-shell-v10";
const SHELL_ASSETS = [
  "./",
  "./index.html",
  "./style.css",
  "./body_map.js",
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

async function handleShellFetch(req, url, backgroundTasks) {
  const cache = await caches.open(SHELL_CACHE);
  // Canonicalize cache key without version query params (e.g. ?v=4) so precached
  // shell entries match immediately and never store duplicate versioned keys.
  const canonicalUrl = url.origin + url.pathname;
  const cached = await cache.match(canonicalUrl);

  const networkFetch = (
    req.mode === "navigate"
      ? fetch(req)
      : fetch(req, { cache: "no-cache" })
  ).then(async res => {
    if (res && res.status === 200 && res.type === "basic" && !res.redirected) {
      await cache.put(canonicalUrl, res.clone());
    }
    return res;
  });

  if (cached) {
    backgroundTasks.push(networkFetch.catch(() => {}));
    return cached;
  }

  try {
    return await networkFetch;
  } catch (err) {
    if (req.mode === "navigate") {
      const shell = (await cache.match("./index.html")) || (await cache.match("./"));
      if (shell) return shell;
    }
    throw err;
  }
}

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

  const backgroundTasks = [];
  const responsePromise = handleShellFetch(req, url, backgroundTasks);
  event.respondWith(responsePromise);
  event.waitUntil(
    responsePromise.catch(() => {}).then(() => Promise.allSettled(backgroundTasks))
  );
});
