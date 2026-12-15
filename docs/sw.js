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

// Push from the GitHub job: {title, body, tag}
self.addEventListener('push', e => {
  let d = {};
  try { d = e.data.json(); } catch { d = { title: 'Світло', body: e.data && e.data.text() }; }
  e.waitUntil(self.registration.showNotification(d.title || 'Світло', {
    body: d.body || '',
    tag: d.tag,
    icon: 'icon-192.png',
    badge: 'icon-192.png',
  }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil(clients.matchAll({ type: 'window' }).then(ws => {
    const w = ws.find(c => c.url.startsWith(self.registration.scope));
    return w ? w.focus() : clients.openWindow('./');
  }));
});
