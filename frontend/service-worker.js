const CACHE_NAME = "beckmark-health-v10-production-ui";
const STATIC_ASSETS = [
  "./",
  "./index.html",
  "./styles.css",
  "./production-ui.css",
  "./app.js",
  "./manifest.json",
  "./assets/icon-192.png",
  "./assets/icon-512.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(STATIC_ASSETS)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
    ))
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);

  // Always fetch deployment configuration from the network.
  if (url.pathname.endsWith("/config.js")) {
    return;
  }
  // Never cache API responses, authenticated requests, or cross-origin data.
  if (request.method !== "GET" || url.origin !== self.location.origin || request.headers.has("Authorization")) {
    return;
  }

  event.respondWith(
    caches.match(request).then((cached) => cached || fetch(request).then((response) => {
      if (response.ok && response.type === "basic") {
        const copy = response.clone();
        caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
      }
      return response;
    }).catch(() => {
      if (request.mode === "navigate") return caches.match("./index.html");
      return Response.error();
    }))
  );
});
