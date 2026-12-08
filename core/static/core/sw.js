/* Orionex service worker.
 * - Keeps the member QR pass available with no signal.
 * - Caches static assets (stale-while-revalidate) so repeat visits are fast on mobile data.
 * - Shows a friendly offline page when a page can't be loaded.
 * It never caches HTML pages, so signed-in content is not stored by the worker. */
const VERSION = 'orionex-v2';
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

let passCacheGeneration = 0;

function clearPass() {
  passCacheGeneration++;
  return caches.delete(PASS_CACHE);
}

self.addEventListener('message', (event) => {
  if (event.data === 'clear-pass') event.waitUntil(clearPass());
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
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (request.method === 'POST' && (url.pathname === '/logout/' || url.pathname === '/admin/logout/')) {
    event.waitUntil(clearPass());
    return;
  }
  if (request.method !== 'GET') return;

  if (request.destination === 'image' && /^\/qr\/[0-9a-f-]+\/$/i.test(url.pathname)) {
    const generation = passCacheGeneration;
    event.respondWith((async () => {
      const cache = await caches.open(PASS_CACHE);
      let response;
      try {
        response = await fetch(request);
      } catch (error) {
        if (generation !== passCacheGeneration) throw error;
        return (await cache.match(request)) || Response.error();
      }
      if (generation === passCacheGeneration && response.ok && response.headers.get('X-Orionex-Offline-Pass') === '1') {
        const otherPasses = (await cache.keys()).filter((entry) => entry.url !== request.url);
        await Promise.all(otherPasses.map((entry) => cache.delete(entry)));
        if (generation === passCacheGeneration) await cache.put(request, response.clone());
      } else {
        await cache.delete(request);
      }
      return response;
    })());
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
