/* PWA 支持：manifest + Service Worker 注册 + 安装引导状态
 *
 * 与后端的配合：前端 dist 由 FastAPI 同源托管（单端口 8010），
 * /manifest.webmanifest、/sw.js、/icons/* 都是 dist 根目录下的真实文件，走 SPA 回退里的“真实文件优先”分支。
 *
 * 注意：Service Worker / 安装提示只在“安全上下文”可用 —— HTTPS 站点或 http://localhost。
 * 用 http://192.168.x.x:8010 这类明文 IP 访问时页面照常可用，但浏览器不会注册 SW、也不会弹安装提示，
 * 属于浏览器限制（部署文档 7.13 有说明与两种解决办法：给 8010 套 HTTPS 反代，或在服务器本机用 localhost 访问）。
 */
import { reactive } from 'vue'

const ua = typeof navigator !== 'undefined' ? navigator.userAgent || '' : ''

function standaloneNow() {
  if (typeof window === 'undefined') return false
  return (
    window.matchMedia('(display-mode: standalone)').matches ||
    window.matchMedia('(display-mode: minimal-ui)').matches ||
    window.navigator.standalone === true // iOS Safari
  )
}

const isIOS =
  /iphone|ipad|ipod/i.test(ua) || (typeof navigator !== 'undefined' && navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)

export const pwa = reactive({
  // 浏览器认为可安装（Chrome/Edge 已触发 beforeinstallprompt）
  canPrompt: false,
  // 当前是否以“已安装的应用”方式运行（独立窗口）
  installed: standaloneNow(),
  ios: isIOS,
  // 是否安全上下文（决定 SW / 安装能力是否可用）
  secure: typeof window !== 'undefined' ? window.isSecureContext !== false : false,
  // 浏览器是否支持 SW（用于界面文案区分）
  supported: typeof navigator !== 'undefined' && 'serviceWorker' in navigator,
})

let deferredPrompt = null

/** 初始化：监听安装事件 + 注册 Service Worker。在 main.js 启动时调用一次。 */
export function initPwa() {
  if (typeof window === 'undefined') return

  window.addEventListener('beforeinstallprompt', (e) => {
    // 阻止浏览器默认的迷你横幅，改由应用内「安装到桌面」入口触发，时机与文案更可控
    e.preventDefault()
    deferredPrompt = e
    pwa.canPrompt = true
  })

  window.addEventListener('appinstalled', () => {
    deferredPrompt = null
    pwa.canPrompt = false
    pwa.installed = true
  })

  applyStandaloneViewport()

  // 用户从浏览器菜单手动卸载 / 重新以浏览器打开时同步状态
  try {
    const mq = window.matchMedia('(display-mode: standalone)')
    const onChange = () => { pwa.installed = standaloneNow(); applyStandaloneViewport() }
    if (mq.addEventListener) mq.addEventListener('change', onChange)
    else if (mq.addListener) mq.addListener(onChange)
  } catch { /* 忽略老浏览器 */ }

  registerServiceWorker()
}

/**
 * PWA 独立窗口下禁止双指缩放：手机上误缩放后整页坐标系会错位，
 * 表现为左侧菜单/按钮「看着在、却点不到」。普通浏览器仍保留缩放能力。
 */
function applyStandaloneViewport() {
  if (typeof document === 'undefined') return
  let meta = document.querySelector('meta[name="viewport"]')
  if (!meta) {
    meta = document.createElement('meta')
    meta.name = 'viewport'
    document.head.appendChild(meta)
  }
  const base = 'width=device-width, initial-scale=1.0, viewport-fit=cover, interactive-widget=resizes-content'
  meta.content = pwa.installed ? `${base}, maximum-scale=1.0, user-scalable=no` : base
}

/** 注册 Service Worker（仅生产构建 + 安全上下文；开发服务器不注册，避免热更新被缓存干扰） */
export function registerServiceWorker() {
  if (!('serviceWorker' in navigator)) return
  if (!window.isSecureContext) return
  if (import.meta.env && import.meta.env.DEV) return

  const doRegister = () => {
    navigator.serviceWorker
      .register('/sw.js', { scope: '/' })
      .then((reg) => {
        // 页面重新可见时主动检查一次 sw.js 是否有更新（运维重新 build 并部署后能尽快生效）
        document.addEventListener('visibilitychange', () => {
          if (document.visibilityState === 'visible') reg.update().catch(() => {})
        })
      })
      .catch((err) => {
        // 注册失败不影响主流程，仅提示到控制台便于排查
        console.warn('[PWA] Service Worker 注册失败：', err && err.message ? err.message : err)
      })
  }

  if (document.readyState === 'complete') doRegister()
  else window.addEventListener('load', doRegister, { once: true })
}

/**
 * 触发浏览器原生安装弹窗（仅有 beforeinstallprompt 时可用）。
 * 返回 'accepted' | 'dismissed' | 'unavailable'
 */
export async function promptInstall() {
  if (!deferredPrompt) return 'unavailable'
  const evt = deferredPrompt
  deferredPrompt = null
  pwa.canPrompt = false
  try {
    evt.prompt()
    const choice = await evt.userChoice
    return choice && choice.outcome === 'accepted' ? 'accepted' : 'dismissed'
  } catch (e) {
    return 'unavailable'
  }
}
