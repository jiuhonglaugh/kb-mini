import { reactive } from 'vue'
// Toast 通知改用 vue-sonner 渲染（动画、堆叠、关闭按钮开箱即用），保留 toast() 调用签名不变
import { toast as sonnerToast } from 'vue-sonner'

// 会话 token 备份：cookie 被浏览器/嵌入式预览视口丢弃时，用同源 localStorage 恢复登录态。
// 后端 /api/auth/login 与 /init 会在响应头 X-Access-Token 返回同一个 JWT。
const SESSION_KEY = 'kb_session_token'
export function saveSessionToken(token) {
  try { if (token) localStorage.setItem(SESSION_KEY, token) } catch {}
}
export function clearSessionToken() {
  useBackupToken = false
  try { localStorage.removeItem(SESSION_KEY) } catch {}
}
export function getSessionToken() {
  try { return localStorage.getItem(SESSION_KEY) || '' } catch { return '' }
}
// 默认走 cookie；只有确认 cookie 失效且本地存有同一会话的备份 token 时才启用 Bearer 备份。
let useBackupToken = false
export function enableSessionBackup() {
  useBackupToken = !!getSessionToken()
  return useBackupToken
}

// 全局确认弹窗：await askConfirm(...) 替代原生 confirm
export const confirmState = reactive({ show: false, title: '确认操作', message: '', okText: '确认删除', danger: true, _resolve: null })
export function askConfirm(message, title = '确认操作', okText = '确认删除', danger = true) {
  return new Promise((resolve) => {
    confirmState.title = title
    confirmState.message = message
    confirmState.okText = okText
    confirmState.danger = danger
    confirmState.show = true
    confirmState._resolve = resolve
  })
}
export function answerConfirm(value) {
  confirmState.show = false
  const r = confirmState._resolve
  confirmState._resolve = null
  if (r) r(value)
}

// 带勾选框的确认弹窗：用于"重建/上传时是否去除空行"这类操作选择。
// await askOptionConfirm(...) -> { ok: boolean, checked: boolean }
export const optionConfirmState = reactive({
  show: false, title: '确认操作', message: '', okText: '确认',
  checkLabel: '', checked: false, _resolve: null,
})
export function askOptionConfirm(message, title = '确认操作', okText = '确认', checkLabel = '', checked = false) {
  return new Promise((resolve) => {
    optionConfirmState.title = title
    optionConfirmState.message = message
    optionConfirmState.okText = okText
    optionConfirmState.checkLabel = checkLabel
    optionConfirmState.checked = checked
    optionConfirmState.show = true
    optionConfirmState._resolve = resolve
  })
}
export function answerOptionConfirm(ok) {
  const checked = optionConfirmState.checked
  optionConfirmState.show = false
  const r = optionConfirmState._resolve
  optionConfirmState._resolve = null
  if (r) r({ ok, checked })
}

// 退出登录期间静默所有 401，避免页面组件重新挂载时的请求弹出"凭证无效"
let _suppress401 = false
let _suppressTimer = null
export function suppressAuthErrors(ms = 1200) {
  _suppress401 = true
  if (_suppressTimer) clearTimeout(_suppressTimer)
  _suppressTimer = setTimeout(() => { _suppress401 = false }, ms)
}

// ===== 会话过期重新登录：已登录状态下收到 401 时弹窗输入密码，成功后原样重放被拦下的请求 =====
// 原则：不跳路由、不刷新页面、不清 authState.user —— 当前页面组件与内存里的编辑草稿原样保留，
// 重登只刷新 cookie / 备份 token，然后继续刚才的操作（如保存切块）。
export const reauthState = reactive({ show: false })

// 是否处于已登录会话中（由 store.js 注入）：启动时未登录的 401 不弹重登窗，仍走原登录页逻辑
let _sessionActive = () => false
export function registerSessionProbe(fn) { _sessionActive = fn }

let _reauthPromise = null
let _reauthResolve = null

// 并发 401 合并：同一时间只弹一个窗，所有挂起的请求共享同一次重登结果
function requestReauth() {
  if (_reauthPromise) return _reauthPromise
  reauthState.show = true
  _reauthPromise = new Promise((resolve) => { _reauthResolve = resolve })
  return _reauthPromise
}

// 弹窗内登录成功 / 选择退出登录后调用，唤醒所有挂起的请求
export function completeReauth(ok) {
  reauthState.show = false
  const resolve = _reauthResolve
  _reauthResolve = null
  _reauthPromise = null
  if (resolve) resolve(!!ok)
}

// 错误标题按 HTTP 状态给出类别，message 里才是具体原因（"出错了"只作最后兜底）
const ERROR_TITLES = {
  400: '请求无法处理', 401: '请重新登录', 403: '没有权限', 404: '内容不存在',
  405: '不支持该操作', 409: '操作存在冲突', 413: '文件过大', 415: '格式不支持',
  422: '填写内容不合法', 429: '操作过于频繁',
  500: '服务内部错误', 502: '外部服务异常', 503: '服务暂不可用', 504: '服务响应超时',
}
export function errorTitle(status) {
  if (ERROR_TITLES[status]) return ERROR_TITLES[status]
  if (status >= 500) return '服务异常'
  return '操作未完成'
}
export function toast(message, type = 'info', title = '') {
  const fallback = type === 'error' ? '操作未完成' : type === 'success' ? '成功' : '提示'
  const t = title || fallback
  const opts = { description: String(message ?? ''), duration: 4200, closeButton: true }
  if (type === 'error') sonnerToast.error(t, opts)
  else if (type === 'success') sonnerToast.success(t, opts)
  else sonnerToast(t, opts)
}

// 统一请求封装：凭 cookie 自动带身份；错误自动弹 toast
// 重登成功后原样重放一次；重放仍 401 则按普通错误处理，不再弹窗
export async function api(path, options = {}) {
  try {
    return await send(path, options, true)
  } catch (e) {
    if (e && e._replay) return await send(path, options, false)
    throw e
  }
}

async function send(path, options, allowReauth) {
  const opts = { credentials: 'include', ...options }
  const token = useBackupToken ? getSessionToken() : ''
  if (token) {
    opts.headers = { Authorization: `Bearer ${token}`, ...(opts.headers || {}) }
  }
  const silent = opts.silent === true
  delete opts.silent
  const customTitle = opts.errorTitle || ''
  delete opts.errorTitle
  // 探测会话是否有效时保留本地备份 token（否则 401 会先把备份清掉，后续的 Bearer 重试永远无 token 可用）
  const keepToken = opts.keepToken === true
  delete opts.keepToken
  // 把 params 序列化成查询串（get(path, { params }) 形式）
  if (opts.params && typeof opts.params === 'object') {
    const usp = new URLSearchParams()
    for (const [k, v] of Object.entries(opts.params)) {
      if (v !== undefined && v !== null && v !== '') usp.append(k, String(v))
    }
    const qs = usp.toString()
    if (qs) path += (path.includes('?') ? '&' : '?') + qs
    delete opts.params
  }
  if (opts.body && typeof opts.body !== 'string' && !(opts.body instanceof FormData)) {
    opts.headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) }
    opts.body = JSON.stringify(opts.body)
  }
  let resp, data
  try {
    resp = await fetch(path, opts)
  } catch (e) {
    if (!silent) toast('无法连接服务，请检查后端是否已启动、地址是否可访问', 'error', '网络异常')
    throw e
  }
  try {
    data = await resp.json()
  } catch {
    data = null
  }
  if (!resp.ok) {
    // 优先后端给的 detail（现在所有接口失败都带可读原因）；没有 detail 时（如网关/代理直接返回纯文本）
    // 不能只显示 "Internal Server Error"，要说明是第几层失败、下一步看哪里
    let msg = data && typeof data === 'object' && 'detail' in data ? data.detail : null
    if (msg === null || msg === undefined || msg === '') {
      if (resp.status >= 500) {
        msg = `服务端在 ${resp.status} 时未返回具体原因${resp.statusText ? '（' + resp.statusText + '）' : ''}，请查看后端日志（server.log）；若是反向代理转发，也检查代理是否截断了响应`
      } else {
        msg = resp.statusText ? `${resp.statusText}（HTTP ${resp.status}）` : `请求失败（HTTP ${resp.status}）`
      }
    }
    if (Array.isArray(msg)) msg = msg.map(x => x.msg || JSON.stringify(x)).join('；')
    else if (typeof msg !== 'string') msg = JSON.stringify(msg)
    const err = new Error(msg)
    // 403 统一补一句下一步：告诉用户找谁要权限，而不是只看到「无权限」
    if (resp.status === 403 && typeof msg === 'string' && msg && !/联系|授权|申请/.test(msg)) {
      msg = msg.replace(/[。．.]\s*$/, '') + '。下一步：如需该权限，请联系系统管理员或该知识库创建者在「团队与权限」中授权'
    }
    err.status = resp.status
    if (resp.status === 401) {
      if (!keepToken) clearSessionToken()
      // 会话过期：已登录状态下收到 401（排除登录接口本身、排除主动退出期间的静默窗口）
      // → 弹窗重登，不跳路由不刷新；重登成功则抛出重放信号，由 api() 用原始参数重放一次
      const isLoginCall = path.startsWith('/api/auth/login')
      if (allowReauth && !isLoginCall && !_suppress401 && _sessionActive()) {
        const ok = await requestReauth()
        if (ok) {
          const replay = new Error('会话已续期，重放请求')
          replay._replay = true
          throw replay
        }
        // 用户在弹窗里选择退出登录：挂起的请求统一作废，不逐个弹 401 toast
        throw err
      }
    }
    const muted = _suppress401 && resp.status === 401
    if (!silent && !muted) toast(err.message, 'error', customTitle || errorTitle(resp.status))
    throw err
  }
  const issued = resp.headers.get('X-Access-Token')
  if (issued) saveSessionToken(issued)
  return data
}

export const get = (p, o) => api(p, { ...o })
export const post = (p, body, o) => api(p, { method: 'POST', body, ...o })
export const del = (p, o) => api(p, { method: 'DELETE', ...o })
export const put = (p, body, o) => api(p, { method: 'PUT', body, ...o })
