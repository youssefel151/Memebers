/* Orionex service worker.
 * - Keeps the member QR pass available with no signal.
 * - Caches static assets (stale-while-revalidate) so repeat visits are fast on mobile data.
 * - Shows a friendly offline page when a page can't be loaded.
 * It never caches HTML pages, so signed-in content is not stored by the worker. */
const VERSION = 'orionex-v1';
const STATIC_CACHE = VERSION + '-static';
const PASS_CACHE = VERSION + '-pass';
const OFFLINE_URL = '/offline/';

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE)
      .then((cache) => cache.add(new Request(OFFLINE_URL, { cache: 'reload' })))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key.startsWith('orionex-') && !key.startsWith(VERSION)).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

// The page asks us to forget the cached pass when the member signs out.
self.addEventListener('message', (event) => {
  if (event.data === 'clear-pass') event.waitUntil(caches.delete(PASS_CACHE));
});

function staleWhileRevalidate(request, cacheName) {
  return caches.open(cacheName).then((cache) =>
    cache.match(request).then((cached) => {
      const network = fetch(request)
        .then((response) => {
          if (response && response.status === 200) cache.put(request, response.clone());
          return response;
        })
        .catch(() => cached);
      return cached || network;
    })
  );
}

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (/^\/qr\/[0-9a-f-]+\/?$/i.test(url.pathname)) {
    event.respondWith(staleWhileRevalidate(request, PASS_CACHE));
    return;
  }
  if (url.pathname.startsWith('/static/')) {
    event.respondWith(staleWhileRevalidate(request, STATIC_CACHE));
    return;
  }
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request).catch(() => caches.match(OFFLINE_URL).then((r) => r || Response.error()))
    );
  }
});
