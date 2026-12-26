// 全局认证状态：登录/登出后立即更新，避免"必须刷新才显示侧边栏"
import { reactive } from 'vue'
import { get, clearSessionToken, enableSessionBackup } from './api'

export const authState = reactive({
  ready: false, // 身份是否已判定完成
  user: null,   // 当前登录用户
})

// 从后端拉取当前用户，更新全局状态。返回是否登录。
// 幂等：路由守卫与 App 挂载可能同时触发，共享同一次请求，避免重复调用。
let _loading = null
export async function loadUser() {
  if (_loading) return _loading
  _loading = (async () => {
    try {
      try {
        authState.user = await get('/api/auth/me', { silent: true })
      } catch {
        // cookie 丢失（例如浏览器/嵌入式视口隔离）时，尝试用同源 localStorage 备份恢复会话
        if (!enableSessionBackup()) throw new Error('no session')
        authState.user = await get('/api/auth/me', { silent: true })
      }
      return !!authState.user
    } catch {
      clearSessionToken()
      authState.user = null
      return false
    } finally {
      authState.ready = true
      _loading = null
    }
  })()
  return _loading
}

export function clearUser() {
  authState.user = null
  clearSessionToken()
}
