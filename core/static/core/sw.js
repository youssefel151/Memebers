/* Only public static assets and the generic offline page are cached. */
const STATIC_CACHE = 'orionex-v3-static';
const OFFLINE_URL = '/offline/';

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(STATIC_CACHE)
    .then((cache) => cache.add(new Request(OFFLINE_URL, { cache: 'reload' })))
    .then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((key) => key.startsWith('orionex-') && key !== STATIC_CACHE)
      .map((key) => caches.delete(key))))
    .then(() => self.clients.claim()));
});

async function staticAsset(event, immutable) {
  const { request } = event;
  const cache = await caches.open(STATIC_CACHE);
  const cached = await cache.match(request);
  if (immutable && cached) return cached;
  const refresh = fetch(request).then(async (response) => {
    const control = response.headers.get('Cache-Control') || '';
    if (response.ok && !response.redirected && !/\b(no-store|private)\b/i.test(control)) {
      await cache.put(request, response.clone()).catch(() => {});
    }
    return response;
  }).catch(() => cached || Response.error());
  if (cached) {
    event.waitUntil(refresh);
    return cached;
  }
  return refresh;
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || request.method !== 'GET') return;
  if (url.pathname.startsWith('/static/')) {
    event.respondWith(staticAsset(event, /\.[0-9a-f]{12}\.[^./]+$/.test(url.pathname)));
  } else if (request.mode === 'navigate') {
    event.respondWith(fetch(request).catch(() => caches.match(OFFLINE_URL).then((page) => page || Response.error())));
  }
});
