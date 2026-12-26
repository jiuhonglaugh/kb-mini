// 解析与切块页共享状态：方法共享范围、知识库列表、受影响文档提示、通用小工具
import { ref, computed } from 'vue'
import { get, post, toast } from '../../api'

export function useChunkShared() {
// ===== 方法共享范围：我的方法 / 团队共享方法 =====
const methodScopes = ref([])       // 来源 /api/chunk-methods、/api/parse-methods 的 scopes
const scopeKey = ref('personal')   // personal 或 team:<team_id>
const scopeIsTeam = computed(() => scopeKey.value.startsWith('team:'))
const currentScopeTeamId = computed(() => (scopeIsTeam.value ? Number(scopeKey.value.slice(5)) : 0))
const currentScopeInfo = computed(() => methodScopes.value.find(s => (s.scope === 'team' ? `team:${s.team_id}` : 'personal') === scopeKey.value) || null)
const canCreateInScope = computed(() => scopeKey.value === 'personal' || Boolean(currentScopeInfo.value?.can_edit))
const scopeReadOnly = computed(() => !canCreateInScope.value)

  const scopeResetters = []
  function onScopeReset(fn) { scopeResetters.push(fn) }
  function runScopeReset() { scopeResetters.forEach(fn => { try { fn() } catch { /* ignore */ } }) }

function setMethodScopes(scopes) {
  const items = (Array.isArray(scopes) && scopes.length) ? scopes : [{ scope: 'user', team_id: 0, label: '我的方法', can_edit: true }]
  methodScopes.value = items
  const valid = items.some(s => (s.scope === 'team' ? `team:${s.team_id}` : 'personal') === scopeKey.value)
  if (!valid) { scopeKey.value = 'personal'; runScopeReset() }
}
function inScope(m) {
  if (!m || m.is_builtin || m.builtin) return true
  if (!scopeIsTeam.value) return !m.teamId
  return m.teamId === currentScopeTeamId.value
}
function canEditMethod(m) {
  if (!m || m.is_builtin || m.builtin) return false
  return !(m.teamId && m.canEdit === false)
}
function switchScope(key) {
  if (key === scopeKey.value) return
  scopeKey.value = key
  runScopeReset()
}

const rebuildPrompt = ref(null)
// 提交/保存后查询受影响的文档；有则弹窗提示并支持一键重建
async function checkAffected(kind, id, name) {
  if (!id) return
  try {
    const r = await get(`/api/${kind}-methods/${encodeURIComponent(id)}/affected-documents`)
    if (r && r.total > 0) {
      rebuildPrompt.value = { kind, id, name, total: r.total, used: r.used || 0, bound: r.bound || 0, docs: r.documents || [], loading: false }
    }
  } catch { /* 查询失败不打扰提交结果 */ }
}
async function rebuildAffected() {
  const p = rebuildPrompt.value
  if (!p || p.loading) return
  p.loading = true
  try {
    const r = await post('/api/documents/batch-reindex', { ids: p.docs.map(d => d.id) })
    rebuildPrompt.value = null
    toast(`已开始后台重建 ${r.total_files || p.total} 篇文档，进度可在对应知识库详情查看`, 'success')
  } catch { p.loading = false }
}

const kbs = ref([])
async function loadKbs() {
  try { kbs.value = await get('/api/my-kbs') } catch { kbs.value = [] }
}

function lineClass(ln) {
  if (ln.startsWith('[error]') || ln.startsWith('[stderr]')) return 'err'
  if (ln.startsWith('[warn]')) return 'warn'
  if (ln.startsWith('[done]')) return 'done'
  return 'plain'
}

async function copyText(text, label) {
  if (!text) return
  try {
    if (navigator.clipboard && window.isSecureContext) await navigator.clipboard.writeText(text)
    else {
      const ta = document.createElement('textarea'); ta.value = text
      ta.style.position = 'fixed'; ta.style.opacity = '0'
      document.body.appendChild(ta); ta.select(); document.execCommand('copy'); document.body.removeChild(ta)
    }
    toast(`${label}已复制`, 'success')
  } catch { toast('复制失败，请手动选中', 'error') }
}

function uid(prefix) {
  return prefix + '_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2, 7)
}

  return {
    methodScopes, scopeKey, scopeIsTeam, currentScopeTeamId, currentScopeInfo,
    canCreateInScope, scopeReadOnly, setMethodScopes, inScope, canEditMethod, switchScope,
    onScopeReset, kbs, loadKbs, rebuildPrompt, checkAffected, rebuildAffected,
    lineClass, copyText, uid,
  }
}
