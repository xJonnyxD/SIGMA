/**
 * SIGMA v2 — Service Worker (PWA)
 * Cache-first para assets estáticos, network-first para páginas Django.
 */

const CACHE_NAME = 'sigma-v2-cache';
const STATIC_ASSETS = [
  '/static/core/css/sigma.css',
  'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap',
];

self.addEventListener('install', function(event) {
  event.waitUntil(
    caches.open(CACHE_NAME).then(function(cache) {
      return cache.addAll(STATIC_ASSETS);
    })
  );
  self.skipWaiting();
});

self.addEventListener('activate', function(event) {
  event.waitUntil(
    caches.keys().then(function(keys) {
      return Promise.all(
        keys.filter(function(k) { return k !== CACHE_NAME; })
            .map(function(k) { return caches.delete(k); })
      );
    })
  );
  self.clients.claim();
});

self.addEventListener('fetch', function(event) {
  var req = event.request;

  // Solo GET
  if (req.method !== 'GET') return;

  // Assets estáticos → cache-first
  if (req.url.includes('/static/')) {
    event.respondWith(
      caches.match(req).then(function(cached) {
        return cached || fetch(req).then(function(response) {
          var clone = response.clone();
          caches.open(CACHE_NAME).then(function(cache) { cache.put(req, clone); });
          return response;
        });
      })
    );
    return;
  }

  // Páginas Django → network-first (siempre frescas)
  event.respondWith(
    fetch(req).catch(function() {
      return caches.match(req);
    })
  );
});
