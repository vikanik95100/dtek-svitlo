// Network-first for everything; falls back to cache when offline (e.g. no power → no Wi-Fi).
const CACHE = 'svitlo-v2';
const SHELL = ['./', 'index.html', 'manifest.webmanifest', 'icon-192.png', 'icon-180.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET' || !e.request.url.startsWith(self.registration.scope)) return;
  e.respondWith(
    fetch(e.request)
      .then(r => {
        const copy = r.clone();
        const key = e.request.url.split('?')[0];
        caches.open(CACHE).then(c => c.put(key, copy));
        return r;
      })
      .catch(() => caches.match(e.request.url.split('?')[0]))
  );
});
