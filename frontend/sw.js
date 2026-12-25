/* FreshKart PWA Service Worker — App Shell Cache + Live Network-Only APIs */
const CACHE_NAME = 'freshkart-pwa-v8';

const APP_SHELL = [
  '/apps/supermarket_customer_app-v2.html',
  '/apps/supermarket_delivery_partner_app-v3.html',
  '/apps/fk_api_bridge.js',
  '/apps/zepto_theme.css',
  '/apps/zepto_ui.js',
  '/apps/live_map.js',
  '/apps/images/banner-produce.jpg',
  '/apps/pwa_mobile.js',
  '/apps/manifest-customer.json',
  '/apps/manifest-partner.json',
  '/apps/icons/customer-192.png',
  '/apps/icons/customer-512.png',
  '/apps/icons/customer-maskable-512.png',
  '/apps/icons/partner-192.png',
  '/apps/icons/partner-512.png',
  '/apps/icons/partner-maskable-512.png',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => cache.addAll(APP_SHELL))
      .then(() => self.skipWaiting())
      .catch(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);

  // Never cache live backend API or health endpoints
  if (url.pathname.startsWith('/api/') || url.pathname === '/health') {
    event.respondWith(
      fetch(req).catch(() =>
        new Response(
          JSON.stringify({ detail: 'Offline — reconnect to mobile data or Wi-Fi to sync.' }),
          { status: 503, headers: { 'Content-Type': 'application/json' } }
        )
      )
    );
    return;
  }

  // Only handle same-origin /apps/ resources
  if (url.origin !== self.location.origin || !url.pathname.startsWith('/apps/')) return;

  // Network-first for HTML & JS so updates arrive immediately; fallback to cache offline
  if (req.mode === 'navigate' || url.pathname.endsWith('.html') || url.pathname.endsWith('.js')) {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res && res.status === 200) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
          }
          return res;
        })
        .catch(() => caches.match(req, { ignoreSearch: true }))
    );
    return;
  }

  // Cache-first for icons and manifests
  event.respondWith(
    caches.match(req).then((cached) => {
      if (cached) return cached;
      return fetch(req).then((res) => {
        if (res && res.status === 200) {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
        }
        return res;
      });
    })
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const targetUrl = (event.notification.data && event.notification.data.url) || '/apps/';
  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true }).then((winClients) => {
      for (const client of winClients) {
        if (client.url.includes('/apps/') && 'focus' in client) return client.focus();
      }
      if (clients.openWindow) return clients.openWindow(targetUrl);
    })
  );
});
