// 切块方法与切块工作区状态
import { ref, computed, nextTick, watch } from 'vue'
import { get, post, del, toast } from '../../api'
import { ALL_TYPES } from '../../filetypes'
import { TEMPLATE, MD_TEMPLATE, JSON_TEMPLATE, CSV_TEMPLATE } from './templates'

export function useChunkMethods(shared) {
  const {
    scopeKey, scopeIsTeam, currentScopeTeamId, currentScopeInfo,
    canCreateInScope, inScope, canEditMethod, setMethodScopes,
    kbs, loadKbs, checkAffected, copyText, lineClass, uid, onScopeReset,
  } = shared

const STORE_KEY = 'chunkdev_methods_v1'

function mkMethod(id, name, types, code, groupId = '', sortOrder = 0) {
  // committedCode=已提交（正式切块逻辑）; savedCode=已保存草稿（用于测试）; docTestedCode=最近一次测试通过的代码（任意来源：粘贴/上传/文档）
  // groupId=所属分组（''=未分组，'__builtin__'=内置）; sortOrder=组内排序
  return { id, name, types, code, committedCode: code, savedCode: code, docTestedCode: '', enabled: true, groupId, sortOrder }
}
function defaultMethods() {
  return [
    mkMethod('m_general', '通用段落切块', ['txt', 'md'], TEMPLATE),
    mkMethod('m_md', 'Markdown 标题切块', ['md'], MD_TEMPLATE),
    mkMethod('m_json', 'JSON 结构切块', ['json'], JSON_TEMPLATE),
    mkMethod('m_csv', 'CSV 按行切块', ['csv'], CSV_TEMPLATE),
  ]
}

function fromBackend(m) {
  const committed = m.code || m.committedCode || TEMPLATE
  const builtin = !!m.is_builtin
  return {
    id: m.id,
    name: m.name,
    types: Array.isArray(m.types) ? m.types : [],
    enabled: m.enabled !== false,
    is_builtin: builtin,
    isDefault: !!m.is_default,
    code: committed,
    committedCode: committed,
    savedCode: m.draft_code !== undefined ? m.draft_code : (m.savedCode ?? committed),
    docTestedCode: m.docTestedCode ?? '',
    groupId: builtin ? '__builtin__' : (m.scope === 'team' ? '' : (m.group_id || '')),
    sortOrder: m.sort_order || 0,
    // 共享范围：team 方法全团队可见，canEdit=false 时前端只读
    teamId: m.scope === 'team' ? (m.team_id || 0) : 0,
    teamName: m.team_name || '',
    canEdit: m.can_edit !== false,
  }
}
function loadMethodsLocal() {
  try {
    const raw = localStorage.getItem(STORE_KEY)
    if (raw) {
      const arr = JSON.parse(raw)
      if (Array.isArray(arr) && arr.length) {
        return arr.map(m => {
          const committed = m.committedCode ?? m.code ?? TEMPLATE
          return {
            ...m,
            types: Array.isArray(m.types) ? m.types : ['txt'],
            committedCode: committed,
            savedCode: m.savedCode ?? committed,
            docTestedCode: m.docTestedCode ?? '',
          }
        })
      }
    }
  } catch { /* ignore */ }
  return defaultMethods()
}
function cacheLocal() {
  // 内置方法来自后端常量，不写入本地缓存，避免降级时混入过期副本。
  try { localStorage.setItem(STORE_KEY, JSON.stringify(methods.value.filter(m => !m.is_builtin && !m.teamId))) } catch { /* ignore */ }
}

// 后端持久化：用户内按 id upsert。saveCode 只存草稿，commit 才写正式代码。
async function persistMethod(m, commit = false) {
  if (isBuiltin(m)) return
  if (m.teamId && m.canEdit === false) return  // 团队共享只读方法不回写
  try {
    await post('/api/chunk-methods', {
      id: m.id, name: m.name,
      code: m.committedCode || '', draft_code: m.savedCode || '',
      types: m.types || [],
      enabled: !!m.enabled, commit,
      group_id: m.teamId ? '' : (m.groupId || ''), sort_order: m.sortOrder || 0,
      scope: m.teamId ? 'team' : 'user', team_id: m.teamId || 0,
    })
  } catch { /* 后端不可用时静默，仍保留本地 */ }
}
async function removeMethodRemote(id) {
  try { await del(`/api/chunk-methods/${encodeURIComponent(id)}`) } catch { /* ignore */ }
}
async function setChunkDefault(m) {
  if (m.teamId) { toast('团队共享方法不能设为个人默认，请在知识库「切块设置」里按类型绑定', 'error'); return }
  try {
    const target = m.isDefault ? '' : m.id
    if (target) await post(`/api/chunk-methods/${encodeURIComponent(target)}/default`)
    else await post('/api/chunk-methods/default')
    methods.value.forEach(x => { if (!x.is_builtin) x.isDefault = x.id === target })
    cacheLocal()
    toast(target ? `已设为默认切块方法：${m.name}` : '已取消默认切块方法', 'success')
  } catch (e) { /* 失败原因已由 api 层统一提示（含标题） */ }
}

// 分组远端持久化
async function saveGroupRemote(g) {
  try { await post('/api/chunk-method-groups', { id: g.id, name: g.name, sort_order: g.sort_order || 0 }) } catch { /* 后端不可用时静默 */ }
}
async function removeGroupRemote(id) {
  try { await del(`/api/chunk-method-groups/${encodeURIComponent(id)}`) } catch { /* ignore */ }
}

const methods = ref([])
const groups = ref([])   // 自定义分组 [{id, name, sort_order}]
const scopedMethods = computed(() => methods.value.filter(inScope))
const codeReadOnly = computed(() => { const m = currentMethod.value; return !!(m && m.teamId && m.canEdit === false) })
const activeId = ref('')
const searchName = ref('')
const selectedTypes = ref([])
const typeQuery = ref('')
const typeOpen = ref(false)
const typeEditId = ref('')   // 正在编辑支持类型的方法 id（方法卡片内联编辑）
const editingId = ref('')
const editingName = ref('')
// 分组交互
const collapsedGroups = ref({})        // { [groupId|'__ungrouped__'|'__builtin__']: boolean } true=折叠
const editingGroupId = ref('')         // 正在重命名的分组 id
const editingGroupName = ref('')
const moveMenuId = ref('')             // 正在展示"移动到"菜单的方法 id
const pendingDeleteGroup = ref(null)   // 待确认删除的分组

// 引用确认
const confirmData = ref(null)
const confirmBusy = ref(false)
const confirmTitle = computed(() => {
  if (!confirmData.value) return ''
  const a = confirmData.value.action
  return a === 'delete' ? '删除切块方法' : a === 'disable' ? '禁用切块方法' : '启用切块方法'
})

const code = ref(TEMPLATE)
// 提交 diff 弹窗
const diffData = ref(null)
// 提交/保存后的受影响文档提示（一键重建）
const chunkSize = ref(500)
const chunkOverlap = ref(0)
const source = ref('paste')
const pasteText = ref('')
const docs = ref([])
const selKb = ref('')
const selDoc = ref('')
const docText = ref('')
const docLoading = ref(false)
const uploadName = ref('')
const uploadError = ref('')
const dragOver = ref(false)
const fileInput = ref(null)

const running = ref(false)
const result = ref(null)

// 分页
const page = ref(1)
const pageSize = ref(2)

const currentMethod = computed(() => scopedMethods.value.find(m => m.id === activeId.value) || null)
// 内置方法折叠状态；搜索/筛选有内容时自动展开，避免藏住匹配结果
const builtinOpen = ref(false)
const filteredAll = computed(() => {
  let list = scopedMethods.value
  const kw = searchName.value.trim().toLowerCase()
  if (kw) list = list.filter(m => (m.name || '').toLowerCase().includes(kw))
  if (selectedTypes.value.length) {
    list = list.filter(m => (m.types || []).some(t => selectedTypes.value.includes(t)))
  }
  return list
})
const hasFilter = computed(() => !!(searchName.value.trim() || selectedTypes.value.length))
const showBuiltinOpen = computed(() => builtinOpen.value || hasFilter.value)
const customMethods = computed(() => filteredAll.value.filter(m => !m.is_builtin))
const builtinMethods = computed(() => filteredAll.value.filter(m => m.is_builtin))
const ungroupedMethods = computed(() => customMethods.value.filter(m => !m.groupId))
const methodsOfGroup = (gid) => customMethods.value.filter(m => m.groupId === gid)
// 全量计数（不受搜索/筛选影响）——用于判断"空分组才能删除"
const groupRealCount = (gid) => scopedMethods.value.filter(m => !m.is_builtin && m.groupId === gid).length
// 某分组是否有可见方法（用于搜索/筛选时隐藏空组）
const groupHasVisible = (gid) => methodsOfGroup(gid).length > 0
// 折叠状态：有筛选时强制展开
const isGroupCollapsed = (key) => {
  if (hasFilter.value) return false
  if (key in collapsedGroups.value) return !!collapsedGroups.value[key]
  return key === '__builtin__'  // 内置默认折叠，其余默认展开
}
const toggleGroup = (key) => { collapsedGroups.value[key] = !isGroupCollapsed(key) }
// 渲染分区：未分组 → 各自定义分组 → 内置
const ungroupedKey = '__ungrouped__'
const renderSections = computed(() => {
  const sections = []
  if (ungroupedMethods.value.length) {
    sections.push({ key: ungroupedKey, label: '未分组', kind: 'ungrouped', methods: ungroupedMethods.value })
  }
  for (const g of groups.value.slice().sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0))) {
    const ms = methodsOfGroup(g.id)
    if (hasFilter.value && !ms.length) continue  // 筛选时隐藏空组
    sections.push({ key: g.id, label: g.name, kind: 'custom', group: g, methods: ms })
  }
  if (builtinMethods.value.length) {
    sections.push({ key: '__builtin__', label: '系统内置方法', kind: 'builtin', methods: builtinMethods.value })
  }
  return sections
})
const filteredTypeOptions = computed(() => {
  const q = typeQuery.value.trim().toLowerCase()
  return q ? ALL_TYPES.filter(t => t.includes(q)) : ALL_TYPES
})

const codeLineCount = computed(() => (code.value || '').split('\n').length)
const inputText = computed(() => {
  if (source.value === 'paste') return pasteText.value
  if (source.value === 'doc') return docText.value
  return uploadText.value
})
const uploadText = ref('')
const chunks = computed(() => result.value?.chunks || [])
const consoleText = computed(() => result.value?.console || '')
const consoleLines = computed(() => consoleText.value.split('\n'))
const lastError = computed(() => result.value?.error || '')
const totalPages = computed(() => Math.max(1, Math.ceil(chunks.value.length / pageSize.value)))
const pagedChunks = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return chunks.value.slice(start, start + pageSize.value).map((text, i) => ({
    text, index: start + i, lines: String(text).split('\n'),
  }))
})
// 结果分两列：奇数列（第1/3/5块）在左，偶数列（第2/4/6块）在右，各自从上往下
const chunkCols = computed(() => {
  const left = [], right = []
  pagedChunks.value.forEach((it, k) => (k % 2 === 0 ? left : right).push(it))
  return [left, right]
})
const codeStatus = computed(() => {
  const m = currentMethod.value
  if (!m) return { text: '未选择方法', cls: '' }
  if (code.value !== (m.savedCode || '')) return { text: '有未保存的修改', cls: 'st-dirty' }
  if (!m.savedCode) return { text: '尚无已保存代码', cls: '' }
  if (m.savedCode !== m.committedCode) {
    return m.docTestedCode === m.savedCode
      ? { text: '已测试 · 可提交', cls: 'st-ready' }
      : { text: '已保存 · 请先测试后提交', cls: 'st-saved' }
  }
  return { text: '与已提交版本一致', cls: 'ok' }
})
const canCommit = computed(() => {
  const m = currentMethod.value
  return !!(m && m.savedCode && m.docTestedCode === m.savedCode && m.savedCode !== m.committedCode)
})

watch(chunks, () => { page.value = 1 })
watch(pageSize, () => { page.value = 1 })
watch(methods, (v) => {
  try { localStorage.setItem(STORE_KEY, JSON.stringify(v)) } catch { /* ignore */ }
}, { deep: true })

function toggleType(t) {
  const i = selectedTypes.value.indexOf(t)
  if (i >= 0) selectedTypes.value.splice(i, 1)
  else selectedTypes.value.push(t)
}
function selectAllTypes() { selectedTypes.value = [...ALL_TYPES] }

// 内置方法只读守卫
function isBuiltin(m) { return !!(m && m.is_builtin) }

// 方法「支持类型」内联编辑
function openTypeEdit(m) { if (isBuiltin(m) || !canEditMethod(m)) return; typeEditId.value = typeEditId.value === m.id ? '' : m.id }
function toggleMethodType(m, t) {
  if (isBuiltin(m)) return
  const arr = Array.isArray(m.types) ? m.types : (m.types = [])
  const i = arr.indexOf(t)
  if (i >= 0) arr.splice(i, 1)
  else arr.push(t)
  persistMethod(m)
}
function selectAllMethodTypes(m) {
  if (isBuiltin(m)) return
  m.types = [...ALL_TYPES]
  persistMethod(m)
}

function startEdit(m) {
  if (isBuiltin(m) || !canEditMethod(m)) return
  editingId.value = m.id
  editingName.value = m.name
  nextTick(() => {
    const el = document.querySelector('.mi-name-input')
    if (el) { el.focus(); el.select() }
  })
}
function commitName(m) {
  if (editingId.value !== m.id) return
  const v = (editingName.value || '').trim()
  if (v) { m.name = v; persistMethod(m) }
  editingId.value = ''
}
// ===== 分组操作 =====
function addGroup() {
  const id = 'g' + Date.now()
  const g = { id, name: '新建分组', sort_order: groups.value.length }
  groups.value.push(g)
  saveGroupRemote(g)
  collapsedGroups.value[id] = false
  editingGroupId.value = id
  editingGroupName.value = g.name
  nextTick(() => {
    const el = document.querySelector('.gi-name-input')
    if (el) { el.focus(); el.select() }
  })
  toast('已新建分组，输入名称后回车确认', 'success')
}
function commitGroupName(g) {
  if (editingGroupId.value !== g.id) return
  const v = (editingGroupName.value || '').trim()
  if (v) { g.name = v; saveGroupRemote(g) }
  editingGroupId.value = ''
}
function startEditGroup(g) {
  editingGroupId.value = g.id
  editingGroupName.value = g.name
  nextTick(() => {
    const el = document.querySelector('.gi-name-input')
    if (el) { el.focus(); el.select() }
  })
}
function requestDeleteGroup(g) {
  const count = groupRealCount(g.id)
  if (count) {
    toast(`分组内还有 ${count} 个方法，请先移出后再删除`, 'error')
    return
  }
  pendingDeleteGroup.value = { group: g, count: 0 }
}
function doDeleteGroup() {
  const d = pendingDeleteGroup.value
  if (!d) return
  // 二次校验：仅空分组可删除
  if (groupRealCount(d.group.id)) {
    pendingDeleteGroup.value = null
    toast('分组非空，无法删除', 'error')
    return
  }
  const g = d.group
  groups.value = groups.value.filter(x => x.id !== g.id)
  removeGroupRemote(g.id)
  delete collapsedGroups.value[g.id]
  pendingDeleteGroup.value = null
  toast('已删除分组', 'success')
}
// 把方法移动到目标分组（gid='' 表示未分组）
function moveMethod(m, gid) {
  if (m.teamId) { toast('团队共享方法不支持分组', 'error'); return }
  if (m.groupId === gid) { moveMenuId.value = ''; return }
  m.groupId = gid
  m.sortOrder = methodsOfGroup(gid).length
  persistMethod(m)
  moveMenuId.value = ''
  const label = gid === '' ? '未分组' : (groups.value.find(g => g.id === gid)?.name || '分组')
  toast(`已移动到「${label}」`, 'success')
}

function addMethod() {
  if (!canCreateInScope.value) { toast('当前范围只读：团队共享方法仅团队所有者 / 管理员可新建', 'error'); return }
  const id = 'm' + Date.now()
  const m = mkMethod(id, (scopeIsTeam.value ? '团队共享切块 ' : '未命名切块 ') + (scopedMethods.value.length + 1), ['txt'], TEMPLATE)
  if (scopeIsTeam.value) { m.teamId = currentScopeTeamId.value; m.teamName = currentScopeInfo.value?.label || ''; m.canEdit = true; m.groupId = '' }
  methods.value.unshift(m)
  activeId.value = id
  code.value = TEMPLATE
  searchName.value = ''
  selectedTypes.value = []
  persistMethod(m)
  startEdit(m)
  toast('已新增切块方法，输入名称后回车确认', 'success')
}
function develop(m) {
  activeId.value = m.id
  code.value = m.savedCode || m.committedCode || TEMPLATE
  toast(`已加载「${m.name}」${m.savedCode ? '（已保存的草稿）' : '（已提交的代码）'}`, 'success')
}
// 基于内置方法派生一份可编辑的自定义方法
function duplicateBuiltin(m) {
  if (!canCreateInScope.value) { toast('当前范围只读：团队共享方法仅团队所有者 / 管理员可新建', 'error'); return }
  const id = 'm' + Date.now()
  const srcCode = m.committedCode || m.code || TEMPLATE
  const copy = mkMethod(id, m.name.replace(/内置[·\s]*/g, '').trim() + ' · 副本', [...(m.types || [])], srcCode)
  if (scopeIsTeam.value) { copy.teamId = currentScopeTeamId.value; copy.teamName = currentScopeInfo.value?.label || ''; copy.canEdit = true; copy.groupId = '' }
  methods.value.unshift(copy)
  activeId.value = id
  code.value = copy.committedCode
  searchName.value = ''
  selectedTypes.value = []
  persistMethod(copy, true)
  startEdit(copy)
  toast('已从内置方法派生一份自定义切块，可改名、改类型、改代码', 'success')
}

// ===== 导入 / 导出 =====
// 弹窗与勾选 / 文件解析逻辑在 ./MethodTransfer.vue（切块 / 解析共用）；这里只提供可导出列表与分组，并负责把导入结果写回本地数据与后端
const chunkTransfer = ref(null)
const exportableMethods = computed(() => methods.value.filter(m => !m.is_builtin))
function openExport() { chunkTransfer.value?.openExport() }
function openImport() { chunkTransfer.value?.openImport() }

// 切块方法导入：同名按策略（跳过 / 改名保存 / 覆盖）处理，分组同名复用否则新建
async function applyChunkImport({ chosen, groups: inGroups, strategy }) {
  // 分组映射：同名复用，否则新建；只建被选中方法用到的组
  const usedGids = new Set(chosen.map(m => m.group_id || '').filter(Boolean))
  const gidMap = new Map()
  const newGroups = []
  for (const g of inGroups) {
    if (!usedGids.has(g.id)) continue
    const exist = groups.value.find(x => x.name === g.name)
    if (exist) { gidMap.set(g.id, exist.id); continue }
    const ng = { id: uid('g'), name: g.name, sort_order: g.sort_order || 0 }
    gidMap.set(g.id, ng.id); newGroups.push(ng)
  }
  for (const g of newGroups) { groups.value.push(g); saveGroupRemote(g) }

  let base = Math.max(0, ...methods.value.filter(m => !m.is_builtin).map(m => m.sortOrder || 0))
  const stats = { added: 0, skipped: 0, renamed: 0, overwritten: 0 }
  for (const m of chosen) {
    const gid = m.group_id ? (gidMap.get(m.group_id) || '') : ''
    const types = Array.isArray(m.types) && m.types.length ? m.types : ['txt']
    const code = m.code || ''
    const draft = m.draft_code !== undefined ? m.draft_code : code
    const enabled = m.enabled !== false
    const existing = methods.value.find(x => !x.is_builtin && x.name === m.name)

    if (existing && strategy === 'skip') { stats.skipped++; continue }

    if (existing && strategy === 'overwrite') {
      // 复用现有 id 就地更新，避免重复
      existing.name = m.name; existing.types = types
      existing.committedCode = code; existing.savedCode = draft
      existing.groupId = gid; existing.enabled = enabled; existing.sortOrder = ++base
      await persistMethod(existing, true)
      stats.overwritten++; continue
    }

    // 新建（无同名，或策略为 rename）
    let finalName = m.name
    if (existing && strategy === 'rename') {
      const taken = new Set(methods.value.filter(x => !x.is_builtin).map(x => x.name))
      let n = 1
      while (taken.has(finalName)) { finalName = `${m.name} (导入${n > 1 ? n : ''})`; n++ }
      stats.renamed++
    }
    const nm = mkMethod(uid('m'), finalName, types, code, gid, ++base)
    nm.savedCode = draft; nm.enabled = enabled
    methods.value.push(nm)
    await persistMethod(nm, true)
    stats.added++
  }
  cacheLocal()
  const parts = []
  if (stats.added) parts.push(`新增 ${stats.added}`)
  if (stats.renamed) parts.push(`改名 ${stats.renamed}`)
  if (stats.overwritten) parts.push(`覆盖 ${stats.overwritten}`)
  if (stats.skipped) parts.push(`跳过 ${stats.skipped}`)
  if (newGroups.length) parts.push(`分组 ${newGroups.length}`)
  toast(`导入完成：${parts.join(' · ') || '无变化'}`, 'success')
}

async function checkRefs(m, action) {
  confirmBusy.value = true
  confirmData.value = { method: m, action, refs: null }
  try {
    // 自定义方法切块后，documents.chunker 记为 custom:<方法id>，按此精确检查引用
    const refs = await get('/api/chunk-dev/references', { params: { chunker: `custom:${m.id}` } })
    if (confirmData.value) confirmData.value.refs = refs
  } catch {
    if (confirmData.value) confirmData.value.refs = { total: 0, kbs: [] }
  } finally {
    confirmBusy.value = false
  }
}
function requestRemove(m) { if (isBuiltin(m)) return; checkRefs(m, 'delete') }
function requestToggle(m) { if (isBuiltin(m)) return; checkRefs(m, m.enabled ? 'disable' : 'enable') }
function doConfirm() {
  const d = confirmData.value
  if (!d || confirmBusy.value) return
  const m = d.method
  if (d.action === 'delete') {
    methods.value = methods.value.filter(x => x.id !== m.id)
    removeMethodRemote(m.id)
    if (activeId.value === m.id) {
      activeId.value = methods.value[0]?.id || ''
      if (currentMethod.value) code.value = currentMethod.value.savedCode || currentMethod.value.committedCode || TEMPLATE
    }
    toast('已删除切块方法', 'success')
  } else {
    m.enabled = d.action === 'enable'
    persistMethod(m)
    toast(m.enabled ? '已启用' : '已禁用', 'success')
  }
  confirmData.value = null
}

function resetCode() {
  const m = currentMethod.value
  if (!m || isBuiltin(m)) return
  code.value = m.committedCode || TEMPLATE
  toast('已重置为已提交的代码', 'success')
}
function saveCode() {
  const m = currentMethod.value
  if (!m) { toast('请先从左侧点「开发」选择一个方法', 'warning'); return }
  if (isBuiltin(m)) { toast('内置方法为系统提供，不可编辑', 'warning'); return }
  m.savedCode = code.value
  persistMethod(m)
  toast('已保存当前代码，可用于运行测试', 'success')
}
function onKeydown(e) {
  if ((e.ctrlKey || e.metaKey) && String(e.key || '').toLowerCase() === 's') {
    e.preventDefault()
    saveCode()
  }
}

function lineDiff(oldStr, newStr) {
  const A = String(oldStr || '').split('\n')
  const B = String(newStr || '').split('\n')
  const n = A.length, m = B.length
  const dp = Array.from({ length: n + 1 }, () => new Array(m + 1).fill(0))
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i][j] = A[i] === B[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1])
    }
  }
  const rows = []
  let i = 0, j = 0, on = 1, nn = 1, adds = 0, dels = 0
  while (i < n && j < m) {
    if (A[i] === B[j]) { rows.push({ type: 'ctx', text: A[i], on, nn }); i++; j++; on++; nn++ }
    else if (dp[i + 1][j] >= dp[i][j + 1]) { rows.push({ type: 'del', text: A[i], on, nn: null }); dels++; i++; on++ }
    else { rows.push({ type: 'add', text: B[j], on: null, nn }); adds++; j++; nn++ }
  }
  while (i < n) { rows.push({ type: 'del', text: A[i], on, nn: null }); dels++; i++; on++ }
  while (j < m) { rows.push({ type: 'add', text: B[j], on: null, nn }); adds++; j++; nn++ }
  return { rows, adds, dels }
}
function openCommit() {
  const m = currentMethod.value
  if (!m) { toast('请先从左侧点「开发」选择一个方法', 'warning'); return }
  if (isBuiltin(m)) { toast('内置方法为系统提供，不可提交修改', 'warning'); return }
  if (!m.savedCode) { toast('请先点击「保存」保存当前代码', 'warning'); return }
  if (!m.types || !m.types.length) { toast('提交前请先为该切块方法选择支持的文件类型', 'warning'); openTypeEdit(m); return }
  if (m.docTestedCode !== m.savedCode) {
    toast('请先在「测试数据」里用粘贴文本 / 上传文件 / 已有文档运行一次测试，再提交', 'warning'); return
  }
  if (m.savedCode === m.committedCode) { toast('没有需要提交的变更', 'info'); return }
  const d = lineDiff(m.committedCode || '', m.savedCode || '')
  diffData.value = { method: m, rows: d.rows, adds: d.adds, dels: d.dels }
}
function confirmCommit() {
  const d = diffData.value
  if (!d) return
  const m = d.method
  m.committedCode = m.savedCode
  m.code = m.committedCode
  m.docTestedCode = ''
  persistMethod(m, true)
  diffData.value = null
  toast('已提交，本次代码已成为正式切块逻辑', 'success')
  checkAffected('chunk', m.id, m.name)
}

async function switchToDoc() {
  source.value = 'doc'
  await loadKbs()
  if (selKb.value) {
    await loadDocsForKb(selKb.value)
  }
}
async function loadDocsForKb(kbId) {
  const prevDoc = selDoc.value
  try { docs.value = await get(`/api/kbs/${kbId}/document-list`) } catch { docs.value = [] }
  // 若之前选中的文档仍在列表里则保留，否则清空（避免指向已删除文档）
  if (prevDoc && docs.value.some(d => String(d.id) === String(prevDoc))) {
    selDoc.value = prevDoc
  } else {
    selDoc.value = ''; docText.value = ''
  }
}
async function onKbChange() {
  selDoc.value = ''; docText.value = ''; docs.value = []
  if (!selKb.value) return
  await loadDocsForKb(selKb.value)
}
async function onDocChange() {
  docText.value = ''
  if (!selDoc.value) return
  docLoading.value = true
  try {
    const r = await get(`/api/documents/${selDoc.value}/text`)
    docText.value = r?.text || ''
    if (r?.truncated) toast('文档较长，仅取前 20000 字符用于测试', 'info')
  } catch { toast('加载文档文本失败', 'error') }
  finally { docLoading.value = false }
}

function readFile(file) {
  uploadError.value = ''
  if (!file) return
  uploadName.value = file.name
  const reader = new FileReader()
  reader.onload = () => { uploadText.value = String(reader.result || '') }
  reader.onerror = () => { uploadError.value = '读取文件失败'; uploadText.value = '' }
  reader.readAsText(file, 'utf-8')
}
function onFile(e) { readFile(e.target.files?.[0]) }
function onDrop(e) { dragOver.value = false; readFile(e.dataTransfer?.files?.[0]) }

async function run() {
  const text = inputText.value
  if (!text.trim()) { toast('请先提供测试文本', 'error'); return }
  running.value = true
  result.value = null
  try {
    result.value = await post('/api/chunk-dev/run', {
      code: code.value, text,
      chunk_size: chunkSize.value, chunk_overlap: chunkOverlap.value,
      filename: source.value === 'upload' ? uploadName.value : '',
    })
    // 任意来源（粘贴文本 / 上传文件 / 已有文档）测试成功 → 记录当前代码已通过测试（提交前置条件）
    if (currentMethod.value && !result.value?.error) {
      currentMethod.value.docTestedCode = code.value
    }
  } catch (e) {
    result.value = { chunks: [], console: `[error] 请求失败：${e?.message || e}`, error: String(e) }
  } finally { running.value = false }
}

function copyAllChunks() { copyText(chunks.value.join('\n\n' + '='.repeat(40) + '\n\n'), '全部切块') }

async function init() {
  // 优先从后端加载已持久化的方法；后端为空时用本地默认并种子化到后端
  let loaded = []
  try {
    const r = await get('/api/chunk-methods')
    loaded = (r?.methods || []).map(fromBackend)
    if (r?.scopes) setMethodScopes(r.scopes)
  } catch { /* 后端不可用时回退本地 */ }
  if (loaded.length) {
    methods.value = loaded
    cacheLocal()
  } else {
    methods.value = loadMethodsLocal()
    // 首次使用：把默认方法种子化到后端（内置方法不入用户库）
    methods.value.forEach(m => persistMethod(m, true))
  }
  // 加载自定义分组
  try {
    const r = await get('/api/chunk-method-groups')
    groups.value = r?.groups || []
  } catch { groups.value = [] }
  if (scopedMethods.value.length) {
    const first = scopedMethods.value.find(m => !m.is_builtin) || scopedMethods.value[0]
    activeId.value = first.id
    code.value = first.savedCode || first.committedCode || TEMPLATE
  }
}

  function resetActiveForScope() {
    // 切换范围后当前方法可能已不在范围内（此时 currentMethod 会先变成 null，不能拿它做守卫）
    const cur = currentMethod.value
    if (cur && inScope(cur)) return
    const first = scopedMethods.value[0]
    activeId.value = first ? first.id : ''
    if (first) code.value = first.savedCode || first.committedCode || TEMPLATE
  }
  onScopeReset(resetActiveForScope)

  return {
    methods, groups, scopedMethods, codeReadOnly,
    activeId, searchName, selectedTypes, typeQuery, typeOpen, typeEditId,
    editingId, editingName, collapsedGroups, editingGroupId, editingGroupName, moveMenuId, pendingDeleteGroup,
    confirmData, confirmBusy, confirmTitle,
    code, diffData, chunkSize, chunkOverlap, source, pasteText, docs, selKb, selDoc, docText, docLoading,
    uploadName, uploadError, dragOver, fileInput, running, result,
    page, pageSize, currentMethod, builtinOpen, filteredAll, hasFilter, showBuiltinOpen,
    customMethods, builtinMethods, ungroupedMethods, methodsOfGroup, groupRealCount, groupHasVisible,
    isGroupCollapsed, toggleGroup, ungroupedKey, renderSections, filteredTypeOptions,
    codeLineCount, inputText, uploadText, chunks, consoleText, consoleLines, lastError,
    totalPages, pagedChunks, chunkCols, codeStatus, canCommit,
    toggleType, selectAllTypes, isBuiltin, openTypeEdit, toggleMethodType, selectAllMethodTypes,
    startEdit, commitName, addGroup, commitGroupName, startEditGroup, requestDeleteGroup, doDeleteGroup, setChunkDefault,
    moveMethod, addMethod, develop, duplicateBuiltin,
    chunkTransfer, exportableMethods, openExport, openImport, applyChunkImport,
    checkRefs, requestRemove, requestToggle, doConfirm,
    resetCode, saveCode, onKeydown, lineDiff, openCommit, confirmCommit,
    switchToDoc, loadDocsForKb, onKbChange, onDocChange, readFile, onFile, onDrop, run, copyAllChunks,
    init, resetActiveForScope,
  }
}
