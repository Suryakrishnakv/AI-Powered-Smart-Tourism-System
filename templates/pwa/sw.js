const CACHE_VERSION = 'kerala-smart-tour-v1';
const SHELL_ASSETS = [
    '/offline/',
    '/static/js/pwa-offline.js',
    '/static/images/pwa/icon-192.png',
    '/static/images/pwa/icon-512.png',
    '/static/images/fallbacks/default-kerala.svg',
];

const EXCLUDED_PATH_PREFIXES = ['/accounts/', '/admin/', '/analytics/', '/safety/api/sos/', '/safety/notifications/'];
const TILE_HOST_SUBSTRINGS = ['arcgisonline.com', 'openstreetmap.org', 'opentopomap.org', 'tile.', 'googleapis.com', 'gstatic.com'];

self.addEventListener('install', (event) => {
    event.waitUntil(
        caches.open(CACHE_VERSION)
            .then((cache) => cache.addAll(SHELL_ASSETS))
            .then(() => self.skipWaiting())
    );
});

self.addEventListener('activate', (event) => {
    event.waitUntil(
        caches.keys().then((keys) =>
            Promise.all(keys.filter((k) => k !== CACHE_VERSION).map((k) => caches.delete(k)))
        ).then(() => self.clients.claim())
    );
});

self.addEventListener('fetch', (event) => {
    const req = event.request;
    if (req.method !== 'GET') return;

    const url = new URL(req.url);

    // Never bulk-download or cache third-party map tiles or external APIs
    if (TILE_HOST_SUBSTRINGS.some((sub) => url.hostname.includes(sub))) {
        return;
    }

    // Never cache private account, admin, password/CSRF, or dynamic API responses in SW HTTP cache
    if (url.origin !== self.location.origin) return;
    if (EXCLUDED_PATH_PREFIXES.some((p) => url.pathname.startsWith(p))) return;
    if (url.pathname.includes('/api/')) return;

    // Static assets: cache-first with safe fallback
    if (url.pathname.startsWith('/static/')) {
        event.respondWith(
            caches.match(req).then((cached) =>
                cached || fetch(req).then((resp) => {
                    if (resp && resp.ok) {
                        const clone = resp.clone();
                        caches.open(CACHE_VERSION).then((c) => c.put(req, clone));
                    }
                    return resp;
                })
            )
        );
        return;
    }

    // HTML Navigations: network-first, cache safe public shell or show /offline/ fallback
    if (req.mode === 'navigate') {
        event.respondWith(
            fetch(req)
                .then((resp) => {
                    if (resp && resp.ok && !url.pathname.startsWith('/accounts/')) {
                        const clone = resp.clone();
                        caches.open(CACHE_VERSION).then((c) => c.put(req, clone));
                    }
                    return resp;
                })
                .catch(async () => {
                    const cached = await caches.match(req);
                    return cached || caches.match('/offline/');
                })
        );
    }
});
