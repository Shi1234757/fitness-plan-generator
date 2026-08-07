// Service Worker — 健身计划生成器 PWA
const CACHE_NAME = 'fitness-v1';

// 预缓存静态资源
const PRECACHE_ASSETS = [
  '/',
  '/static/css/app.css',
  '/static/manifest.json',
  '/static/icon-192.png',
  '/static/icon-512.png',
];

// 安装：预缓存核心静态资源
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return Promise.allSettled(
        PRECACHE_ASSETS.map((url) =>
          fetch(url, { credentials: 'include' })
            .then((resp) => {
              if (resp.ok) cache.put(url, resp);
            })
            .catch(() => {})
        )
      );
    })
  );
  self.skipWaiting();
});

// 激活：清理旧缓存
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k !== CACHE_NAME)
          .map((k) => caches.delete(k))
      )
    )
  );
  self.clients.claim();
});

// 请求拦截
self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);

  // API 请求：网络优先（不缓存）
  if (url.pathname.startsWith('/auth/') ||
      url.pathname.startsWith('/body/') ||
      url.pathname.startsWith('/api/') ||
      url.pathname.startsWith('/plan/')) {
    return; // 不做缓存干预，直接走网络
  }

  // 静态资源：缓存优先
  if (url.pathname.startsWith('/static/') &&
      /\.(css|js|png|jpg|svg|woff2?)$/.test(url.pathname)) {
    event.respondWith(
      caches.match(event.request).then((cached) =>
        cached || fetch(event.request)
      )
    );
    return;
  }

  // 页面导航：网络优先，回退到缓存
  event.respondWith(
    fetch(event.request)
      .then((resp) => {
        const cloned = resp.clone();
        caches.open(CACHE_NAME).then((cache) => cache.put(event.request, cloned));
        return resp;
      })
      .catch(() => caches.match(event.request))
  );
});
