/* KB Mini —— Service Worker（PWA）
 *
 * 设计原则（与后端“单端口同源、构建即发布”的方式对齐）：
 *  1. 只缓存“前端外壳与静态资源”，绝不缓存 /api、/mcp 的任何响应 —— 数据永远实时来自后端，
 *     不吃旧数据，也不影响权限判定（权限在后端每次请求实时计算）。
 *  2. 页面导航请求走「网络优先」：在线时总拿到最新 index.html（前端每次 build 后哈希文件名会变，
 *     因此升级不需要清缓存也能生效）；仅当离线/后端不可达时回退到缓存的外壳。
 *  3. 静态资源（/assets/*.js|css、/icons/*）走「缓存优先 + 后台更新」，二次启动秒开。
 *
 * 升级前端：重新 npm run build 后无需改本文件。如需强制丢弃运行时缓存，
 * 把 CACHE_VERSION 加一位（如 v1 → v2），旧缓存在 activate 时自动清除。
 */
const CACHE_VERSION = 'v2'
const SHELL_CACHE = `kb-shell-${CACHE_VERSION}`
const ASSET_CACHE = `kb-assets-${CACHE_VERSION}`
const OWN_CACHES = [SHELL_CACHE, ASSET_CACHE]

// 装机预缓存的最小外壳（都是 dist 根目录下确定存在的文件）
const PRECACHE_URLS = [
  '/',
  '/index.html',
  '/manifest.webmanifest',
  '/favicon.ico',
  '/icons/icon.svg',
  '/icons/icon-192.png',
  '/icons/icon-512.png',
  '/icons/apple-touch-icon.png',
]

// 不进入缓存的路径前缀：后端接口与 MCP 协议（必须实时）
const NEVER_CACHE = ['/api', '/mcp']

const MAX_ASSET_ENTRIES = 120

function isNeverCache(url) {
  return NEVER_CACHE.some((p) => url.pathname === p || url.pathname.startsWith(p + '/'))
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(SHELL_CACHE)
      // 逐个 add，单个文件缺失（如自定义替换过图标）不影响整体安装
      await Promise.all(
        PRECACHE_URLS.map((u) => cache.add(new Request(u, { cache: 'reload' })).catch(() => null))
      )
      await self.skipWaiting()
    })()
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys()
      await Promise.all(keys.filter((k) => !OWN_CACHES.includes(k)).map((k) => caches.delete(k)))
      await self.clients.claim()
    })()
  )
})

async function trimCache(cacheName, maxEntries) {
  const cache = await caches.open(cacheName)
  const keys = await cache.keys()
  if (keys.length <= maxEntries) return
  // 先进先出：删掉最早的若干条
  await Promise.all(keys.slice(0, keys.length - maxEntries).map((k) => cache.delete(k)))
}

// 网络优先：页面导航（拿到最新 index.html），失败时回退缓存外壳
async function handleNavigate(request) {
  try {
    const fresh = await fetch(request)
    if (fresh && fresh.ok) {
      const cache = await caches.open(SHELL_CACHE)
      cache.put('/index.html', fresh.clone()).catch(() => {})
    }
    return fresh
  } catch (e) {
    const cached = (await caches.match('/index.html')) || (await caches.match('/'))
    if (cached) return cached
    return new Response(
      '<!doctype html><meta charset="utf-8"><title>KB Mini 离线</title>' +
        '<body style="font-family:system-ui;padding:40px;color:#1e2433">' +
        '<h3>当前无法连接 KB Mini 服务</h3><p>请检查网络或服务是否已启动，恢复后刷新即可。</p></body>',
      { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } }
    )
  }
}

// 缓存优先 + 后台更新：哈希静态资源、图标
async function handleAsset(request) {
  const cache = await caches.open(ASSET_CACHE)
  const cached = await cache.match(request)
  const network = fetch(request)
    .then((resp) => {
      if (resp && resp.ok && resp.type === 'basic') {
        cache.put(request, resp.clone()).then(() => trimCache(ASSET_CACHE, MAX_ASSET_ENTRIES)).catch(() => {})
      }
      return resp
    })
    .catch(() => null)
  if (cached) return cached
  const fresh = await network
  if (fresh) return fresh
  return Response.error()
}

self.addEventListener('fetch', (event) => {
  const request = event.request
  if (request.method !== 'GET') return

  let url
  try {
    url = new URL(request.url)
  } catch (e) {
    return
  }
  if (url.origin !== self.location.origin) return
  if (isNeverCache(url)) return

  // 页面导航（刷新、地址栏输入、打开桌面应用）
  if (request.mode === 'navigate') {
    event.respondWith(handleNavigate(request))
    return
  }

  // 其余同源静态资源（/assets/*、/icons/*、manifest 等）
  if (url.pathname.startsWith('/assets/') || url.pathname.startsWith('/icons/') || url.pathname === '/manifest.webmanifest') {
    event.respondWith(handleAsset(request))
  }
})

// 允许页面在收到更新提示后主动触发：postMessage({type:'SKIP_WAITING'})
self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') self.skipWaiting()
})
