// 全局「空间范围」状态：个人空间 / 指定团队 / 全部空间（管理员）。
// 顶栏的空间选择器与 Dashboard、审计、反馈等页面共用同一份状态：
// - 选项来自 GET /api/me/scopes（任意登录用户可读，不要求 audit.view）；
// - 默认值按角色给（管理员 = 全部空间，普通用户 = 个人空间）；
// - 用户手动选择后写入 localStorage，刷新与切页保持；换账号或选项失效时回落到默认值。
import { reactive, computed } from 'vue'
import { get } from '../api'

const STORAGE_KEY = 'kb_scope'

export const scopeState = reactive({
  ready: false,      // 选项是否已拉取
  scope: '',         // 当前选择：personal / team:<id> / all
  defaultScope: '',  // 服务端按角色给的默认值
  items: [],
})

// 只在本地校验：空值或不在当前可选列表里都视为失效
function pickValid(items, wanted) {
  if (wanted && items.some((s) => s.scope === wanted)) return wanted
  return ''
}

let _loading = null

export function loadScopes(force = false) {
  if (_loading && !force) return _loading
  _loading = (async () => {
    try {
      const d = await get('/api/me/scopes', { silent: true })
      const items = (d && d.items && d.items.length) ? d.items : [{ scope: 'personal', label: '个人空间' }]
      scopeState.items = items
      scopeState.defaultScope = (d && d.default) || 'personal'
      // 已保存的选择 > 角色默认值 > 列表第一项
      const saved = pickValid(items, localStorage.getItem(STORAGE_KEY))
      const byDefault = pickValid(items, scopeState.defaultScope)
      scopeState.scope = saved || byDefault || items[0].scope
      scopeState.ready = true
    } catch {
      // 拉取失败（弱网/接口异常）时至少保证个人空间可用，不阻塞页面
      scopeState.items = [{ scope: 'personal', label: '个人空间' }]
      scopeState.defaultScope = 'personal'
      scopeState.scope = 'personal'
      scopeState.ready = true
    } finally {
      _loading = null
    }
  })()
  return _loading
}

export function setScope(value) {
  if (!value || value === scopeState.scope) return
  if (!scopeState.items.some((s) => s.scope === value)) return
  scopeState.scope = value
  try { localStorage.setItem(STORAGE_KEY, value) } catch {}
}

export function resetScopes() {
  scopeState.ready = false
  scopeState.scope = ''
  scopeState.defaultScope = ''
  scopeState.items = []
}

export const scopeOptions = computed(() => scopeState.items)
export const currentScope = computed(() => scopeState.scope)
export const scopeLabel = computed(() => {
  const hit = scopeState.items.find((s) => s.scope === scopeState.scope)
  return hit ? hit.label : '个人空间'
})
