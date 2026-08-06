/* ============================================================
   Service Worker - 阶段一：基础缓存
   策略：静态资源 cache-first，API 请求 network-first
   ============================================================ */

const CACHE_NAME = 'fitness-v2';

// 需要预缓存的静态资源
const PRECACHE_URLS = [
    '/',
    '/home',
    '/static/css/app.css',
    '/static/icon-192.png',
    '/static/icon-512.png',
    '/auth/login',
    '/auth/register',
];

self.addEventListener('install', (event) => {
    event.waitUntil(
        caches.open(CACHE_NAME).then((cache) => {
            return cache.addAll(PRECACHE_URLS);
        })
    );
    self.skipWaiting();
});

self.addEventListener('activate', (event) => {
    event.waitUntil(
        caches.keys().then((keys) => {
            return Promise.all(
                keys.filter(key => key !== CACHE_NAME)
                    .map(key => caches.delete(key))
            );
        })
    );
    self.clients.claim();
});

self.addEventListener('fetch', (event) => {
    const url = new URL(event.request.url);

    // API 请求：network-first（不缓存）
    if (url.pathname.startsWith('/auth/') && event.request.method !== 'GET') {
        return; // 不拦截 POST 请求
    }

    // 静态资源：cache-first
    if (url.pathname.startsWith('/static/')) {
        event.respondWith(
            caches.match(event.request).then((cached) => {
                return cached || fetch(event.request).then((response) => {
                    return caches.open(CACHE_NAME).then((cache) => {
                        cache.put(event.request, response.clone());
                        return response;
                    });
                });
            })
        );
        return;
    }

    // 页面请求：network-first
    event.respondWith(
        fetch(event.request).catch(() => {
            return caches.match(event.request);
        })
    );
});
