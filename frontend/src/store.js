// 全局认证状态：登录/登出后立即更新，避免"必须刷新才显示侧边栏"
import { reactive } from 'vue'
import { get, clearSessionToken, enableSessionBackup, registerSessionProbe } from './api'

export const authState = reactive({
  ready: false, // 身份是否已判定完成
  user: null,   // 当前登录用户
})

// 会话是否有效（有当前用户）：api.js 据此判断 401 是"会话过期"（弹窗重登）还是"未登录"（照旧去登录页）
registerSessionProbe(() => !!authState.user)

// 从后端拉取当前用户，更新全局状态。返回是否登录。
// 幂等：路由守卫与 App 挂载可能同时触发，共享同一次请求，避免重复调用。
let _loading = null
export async function loadUser() {
  if (_loading) return _loading
  _loading = (async () => {
    try {
      try {
        // keepToken：本次只是探活，cookie 缺失时先别清掉 localStorage 里的备份 token，留给下面的 Bearer 重试
        authState.user = await get('/api/auth/me', { silent: true, keepToken: true })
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
