// 自定义解析方法状态
import { ref, computed, nextTick, watch } from 'vue'
import { get, post, del, toast } from '../../api'
import { ALL_TYPES } from '../../filetypes'
import { PARSE_TEMPLATES, BUILTIN_PARSE_TYPES } from './templates'

export function useParseMethods(shared) {
  const {
    scopeKey, scopeIsTeam, currentScopeTeamId, currentScopeInfo,
    canCreateInScope, inScope, canEditMethod, setMethodScopes,
    kbs, loadKbs, checkAffected, copyText, lineClass, uid, onScopeReset,
  } = shared

const parseTypeEditId = ref('') // 正在编辑绑定文件类型的解析方法 id
const parseCodeReadOnly = computed(() => { const m = parseActiveMethod.value; return !!(m && m.teamId && m.canEdit === false) })

const scopedParseMethods = computed(() => parseMethods.value.filter(inScope))

const PARSE_STORE_KEY = 'chunkdev_parse_methods_v1'
const PARSE_GROUP_STORE_KEY = 'chunkdev_parse_groups_v1'
const parseMethods = ref([])
const parseGroups = ref([])   // 解析方法自定义分组 [{id, name, sort_order}]
const parseActiveId = ref('')
const parseCode = ref(PARSE_TEMPLATES[0].code)
const parseFileName = ref('')
const parseFileB64 = ref('')
const parseFileSize = ref(0)
const parseDragOver = ref(false)
const parseFileInput = ref(null)
const parseRunning = ref(false)
const parseResult = ref(null)
// 测试文件来源：upload（上传文件）/ doc（已有文档），状态独立避免与切块串台
const parseSource = ref('upload')
const parseSelKb = ref('')
const parseSelDoc = ref('')
const parseDocs = ref([])
const parseDocLoading = ref(false)
// 分组交互
const parseSearchName = ref('')
const parseCollapsedGroups = ref({})
const editingParseGroupId = ref('')
const editingParseGroupName = ref('')
const editingParseId = ref('')
const editingParseName = ref('')
const parseMoveMenuId = ref('')
const pendingDeleteParseMethod = ref(null)
const pendingDeleteParseGroup = ref(null)

const parseActiveMethod = computed(() => scopedParseMethods.value.find(m => m.id === parseActiveId.value) || null)
const parseCodeLineCount = computed(() => (parseCode.value || '').split('\n').length)
const parseConsole = computed(() => parseResult.value?.console || '')
const parseConsoleLines = computed(() => parseConsole.value.split('\n'))
const parseResultText = computed(() => parseResult.value?.text || '')
// 解析结果分页：按行翻页，避免一次性渲染 20 万字符
const parsePage = ref(1)
const parsePageSize = ref(50)
const parseResultLines = computed(() => {
  const t = parseResultText.value
  return t ? t.split('\n') : []
})
const parseTotalPages = computed(() => Math.max(1, Math.ceil(parseResultLines.value.length / parsePageSize.value)))
const parsePagedLines = computed(() => {
  const start = (parsePage.value - 1) * parsePageSize.value
  return parseResultLines.value.slice(start, start + parsePageSize.value)
})
const parsePagedText = computed(() => parsePagedLines.value.join('\n'))
const parsePageFrom = computed(() => parseResultLines.value.length ? (parsePage.value - 1) * parsePageSize.value + 1 : 0)
const parsePageTo = computed(() => Math.min(parsePage.value * parsePageSize.value, parseResultLines.value.length))
watch(parseResultText, () => { parsePage.value = 1 })
watch(parsePageSize, () => { parsePage.value = 1 })

// 分组：分区渲染（未分组 → 各自定义分组 → 内置）
const parseUngroupedKey = '__ungrouped__'
const parseUngroupedMethods = computed(() => scopedParseMethods.value.filter(m => !m.builtin && !m.groupId))
const parseMethodsOfGroup = (gid) => scopedParseMethods.value.filter(m => !m.builtin && m.groupId === gid)
const parseGroupRealCount = (gid) => scopedParseMethods.value.filter(m => !m.builtin && m.groupId === gid).length
const parseIsGroupCollapsed = (key) => {
  if (key in parseCollapsedGroups.value) return !!parseCollapsedGroups.value[key]
  return key === '__builtin__'  // 内置默认折叠
}
const toggleParseGroup = (key) => { parseCollapsedGroups.value[key] = !parseIsGroupCollapsed(key) }
const parseRenderSections = computed(() => {
  const sections = []
  const kw = parseSearchName.value.trim().toLowerCase()
  const match = (m) => !kw || (m.name || '').toLowerCase().includes(kw)
  const ungrouped = parseUngroupedMethods.value.filter(match)
  if (ungrouped.length) sections.push({ key: parseUngroupedKey, label: '未分组', kind: 'ungrouped', methods: ungrouped })
  for (const g of parseGroups.value.slice().sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0))) {
    const ms = parseMethodsOfGroup(g.id).filter(match)
    if (kw && !ms.length) continue
    sections.push({ key: g.id, label: g.name, kind: 'custom', group: g, methods: ms })
  }
  const builtins = scopedParseMethods.value.filter(m => m.builtin && match(m))
  if (builtins.length) sections.push({ key: '__builtin__', label: '系统内置模板', kind: 'builtin', methods: builtins })
  return sections
})

function parseFromBackend(m) {
  const builtin = !!m.is_builtin
  const types = Array.isArray(m.types) ? m.types : []
  return {
    id: m.id, name: m.name,
    code: m.code || '',
    types: builtin ? types : types.slice(0, 1),
    isDefault: !!m.is_default,
    groupId: builtin ? '__builtin__' : (m.scope === 'team' ? '' : (m.group_id || '')),
    sortOrder: m.sort_order || 0,
    builtin,
    teamId: m.scope === 'team' ? (m.team_id || 0) : 0,
    teamName: m.team_name || '',
    canEdit: m.can_edit !== false,
  }
}
function cacheParseLocal() {
  const custom = parseMethods.value.filter(m => !m.builtin && !m.teamId).map(m => ({
    id: m.id, name: m.name, code: m.code, types: (m.types || []).slice(0, 1),
    isDefault: !!m.isDefault, groupId: m.groupId || '', sortOrder: m.sortOrder || 0,
  }))
  try { localStorage.setItem(PARSE_STORE_KEY, JSON.stringify(custom)) } catch { /* ignore */ }
}
function loadParseMethodsLocal() {
  let custom = []
  try {
    const raw = localStorage.getItem(PARSE_STORE_KEY)
    if (raw) {
      const arr = JSON.parse(raw)
      if (Array.isArray(arr)) custom = arr.map(m => ({
        id: m.id, name: m.name, code: m.code || '',
        types: Array.isArray(m.types) ? m.types.slice(0, 1) : [],
        isDefault: !!m.isDefault, groupId: m.groupId || '', sortOrder: m.sortOrder || 0, builtin: false,
      }))
    }
  } catch { /* ignore */ }
  parseMethods.value = [...PARSE_TEMPLATES.map(t => ({ ...t, types: BUILTIN_PARSE_TYPES[t.id] || [], groupId: '', sortOrder: 0 })), ...custom]
}
async function loadParseMethods() {
  // 后端优先：内置模板 + 用户自定义均来自后端（与入库执行完全一致）
  let loaded = []
  try {
    const r = await get('/api/parse-methods')
    loaded = (r?.methods || []).map(parseFromBackend)
    if (r?.scopes) setMethodScopes(r.scopes)
  } catch { /* 后端不可用回退本地 */ }
  if (loaded.length) {
    parseMethods.value = loaded
    cacheParseLocal()
  } else {
    loadParseMethodsLocal()
    // 首次使用：把本地自定义方法种子化到后端
    parseMethods.value.filter(m => !m.builtin).forEach(m => post('/api/parse-methods', {
      id: m.id, name: m.name, code: m.code, types: m.types || [], enabled: true, commit: true,
      group_id: m.groupId || '', sort_order: m.sortOrder || 0,
    }).catch(() => {}))
  }
  // 分组
  let groups = []
  try {
    const r = await get('/api/parse-method-groups')
    groups = r?.groups || []
  } catch { /* ignore */ }
  if (groups.length) {
    parseGroups.value = groups
  } else {
    try {
      const rawG = localStorage.getItem(PARSE_GROUP_STORE_KEY)
      const g = rawG ? JSON.parse(rawG) : []
      if (Array.isArray(g)) parseGroups.value = g
    } catch { /* ignore */ }
  }
  if (!scopedParseMethods.value.some(m => m.id === parseActiveId.value)) {
    const first = scopedParseMethods.value[0]
    parseActiveId.value = first?.id || ''
    parseCode.value = first?.code || ''
  }
}
function persistParseMethods() {
  cacheParseLocal()
  // 幂等 upsert 到后端（解析方法只有一个 code，保存即提交）；团队只读方法不回写
  parseMethods.value.filter(m => !m.builtin && canEditMethod(m)).forEach(m => post('/api/parse-methods', {
    id: m.id, name: m.name, code: m.code, types: m.types || [], enabled: true, commit: true,
    group_id: m.teamId ? '' : (m.groupId || ''), sort_order: m.sortOrder || 0,
    scope: m.teamId ? 'team' : 'user', team_id: m.teamId || 0,
  }).catch(() => {}))
}
async function setParseDefault(m) {
  if (m.teamId) { toast('团队共享方法不能设为个人默认，请在知识库「解析设置」里按类型绑定', 'error'); return }
  try {
    const target = m.isDefault ? '' : m.id
    if (target) await post(`/api/parse-methods/${encodeURIComponent(target)}/default`)
    else await post('/api/parse-methods/default')
    parseMethods.value.forEach(x => { if (!x.builtin) x.isDefault = x.id === target })
    cacheParseLocal()
    toast(target ? `已设为默认解析方法：${m.name}` : '已取消默认解析方法', 'success')
  } catch (e) { /* 失败原因已由 api 层统一提示（含标题） */ }
}
function removeParseMethodRemote(id) {
  del(`/api/parse-methods/${encodeURIComponent(id)}`).catch(() => {})
}
function persistParseGroups() {
  try { localStorage.setItem(PARSE_GROUP_STORE_KEY, JSON.stringify(parseGroups.value)) } catch { /* ignore */ }
  parseGroups.value.forEach(g => post('/api/parse-method-groups', {
    id: g.id, name: g.name, sort_order: g.sort_order || 0,
  }).catch(() => {}))
}
function removeParseGroupRemote(id) {
  del(`/api/parse-method-groups/${encodeURIComponent(id)}`).catch(() => {})
}

// ===== 解析分组操作 =====
function addParseGroup() {
  const id = 'pg' + Date.now()
  const g = { id, name: '新建分组', sort_order: parseGroups.value.length }
  parseGroups.value.push(g)
  persistParseGroups()
  parseCollapsedGroups.value[id] = false
  editingParseGroupId.value = id
  editingParseGroupName.value = g.name
  nextTick(() => {
    const el = document.querySelector('.parse-method-panel .gi-name-input')
    if (el) { el.focus(); el.select() }
  })
  toast('已新建分组，输入名称后回车确认', 'success')
}
function commitParseGroupName(g) {
  if (editingParseGroupId.value !== g.id) return
  const v = (editingParseGroupName.value || '').trim()
  if (v) { g.name = v; persistParseGroups() }
  editingParseGroupId.value = ''
}
function startEditParseGroup(g) {
  editingParseGroupId.value = g.id
  editingParseGroupName.value = g.name
  nextTick(() => {
    const el = document.querySelector('.parse-method-panel .gi-name-input')
    if (el) { el.focus(); el.select() }
  })
}
function requestDeleteParseGroup(g) {
  if (parseGroupRealCount(g.id)) {
    toast(`分组内还有 ${parseGroupRealCount(g.id)} 个方法，请先移出后再删除`, 'error')
    return
  }
  pendingDeleteParseGroup.value = { group: g }
}
function doDeleteParseGroup() {
  const d = pendingDeleteParseGroup.value
  if (!d) return
  if (parseGroupRealCount(d.group.id)) {
    pendingDeleteParseGroup.value = null
    toast('分组非空，无法删除', 'error')
    return
  }
  parseGroups.value = parseGroups.value.filter(x => x.id !== d.group.id)
  persistParseGroups()
  removeParseGroupRemote(d.group.id)
  delete parseCollapsedGroups.value[d.group.id]
  pendingDeleteParseGroup.value = null
  toast('已删除分组', 'success')
}
function moveParseMethod(m, gid) {
  if (m.teamId) { toast('团队共享方法不支持分组', 'error'); return }
  if (m.groupId === gid) { parseMoveMenuId.value = ''; return }
  m.groupId = gid
  m.sortOrder = parseMethodsOfGroup(gid).length
  persistParseMethods()
  parseMoveMenuId.value = ''
  const label = gid === '' ? '未分组' : (parseGroups.value.find(g => g.id === gid)?.name || '分组')
  toast(`已移动到「${label}」`, 'success')
}
function startEditParseName(m) {
  if (m.builtin || !canEditMethod(m)) return
  editingParseId.value = m.id
  editingParseName.value = m.name
  nextTick(() => {
    const el = document.querySelector('.parse-method-panel .mi-name-input')
    if (el) { el.focus(); el.select() }
  })
}
function commitParseName(m) {
  if (editingParseId.value !== m.id) return
  const v = (editingParseName.value || '').trim()
  if (v) { m.name = v; persistParseMethods() }
  editingParseId.value = ''
}
function selectParseMethod(m) {
  // 切走前把当前代码写回当前方法
  if (parseActiveMethod.value && !parseActiveMethod.value.builtin) parseActiveMethod.value.code = parseCode.value
  parseActiveId.value = m.id
  parseCode.value = m.code || ''
  parseResult.value = null
}
function addParseMethod() {
  if (!canCreateInScope.value) { toast('当前范围只读：团队共享方法仅团队所有者 / 管理员可新建', 'error'); return }
  if (parseActiveMethod.value && !parseActiveMethod.value.builtin && canEditMethod(parseActiveMethod.value)) parseActiveMethod.value.code = parseCode.value
  const id = 'p_custom_' + Date.now().toString(36)
  const m = { id, name: (scopeIsTeam.value ? '团队共享解析 ' : '自定义解析 ') + (scopedParseMethods.value.filter(x => !x.builtin).length + 1), code: PARSE_TEMPLATES[0].code, types: [], builtin: false, groupId: '', sortOrder: 0,
    teamId: scopeIsTeam.value ? currentScopeTeamId.value : 0, teamName: scopeIsTeam.value ? (currentScopeInfo.value?.label || '') : '', canEdit: true }
  parseMethods.value.push(m)
  parseActiveId.value = id
  parseCode.value = m.code
  parseSearchName.value = ''
  parseCollapsedGroups.value[parseUngroupedKey] = false
  persistParseMethods()
  startEditParseName(m)
  toast('已新增解析方法，输入名称后回车确认', 'success')
}
function saveParseCode() {
  const m = parseActiveMethod.value
  if (!m || m.builtin) return
  m.code = parseCode.value
  persistParseMethods()
  toast('解析代码已保存', 'success')
  checkAffected('parse', m.id, m.name)
}
function requestDeleteParseMethod(m) {
  if (m.builtin) return
  pendingDeleteParseMethod.value = m
}
function doDeleteParseMethod() {
  const m = pendingDeleteParseMethod.value
  if (!m) return
  parseMethods.value = parseMethods.value.filter(x => x.id !== m.id)
  persistParseMethods()
  removeParseMethodRemote(m.id)
  if (parseActiveId.value === m.id) {
    parseActiveId.value = parseMethods.value[0]?.id || ''
    parseCode.value = parseMethods.value[0]?.code || ''
  }
  pendingDeleteParseMethod.value = null
  toast('已删除', 'success')
}
function readParseFile(file) {
  if (!file) return
  parseFileName.value = file.name
  parseFileSize.value = file.size
  const reader = new FileReader()
  reader.onload = () => {
    const res = String(reader.result || '')
    parseFileB64.value = res.includes(',') ? res.slice(res.indexOf(',') + 1) : res
    parseResult.value = null
  }
  reader.onerror = () => { toast('读取文件失败', 'error'); parseFileB64.value = '' }
  reader.readAsDataURL(file)
}
function onParseFile(e) { readParseFile(e.target.files?.[0]) }
function onParseDrop(e) { parseDragOver.value = false; readParseFile(e.dataTransfer?.files?.[0]) }

// —— 解析测试文件：已有文档（从知识库下载原文件）——
async function switchParseToDoc() {
  parseSource.value = 'doc'
  await loadKbs()  // 复用切块的 loadKbs，确保知识库列表最新
  if (parseSelKb.value) await parseLoadDocsForKb(parseSelKb.value)
}
async function parseLoadDocsForKb(kbId) {
  const prev = parseSelDoc.value
  try { parseDocs.value = await get(`/api/kbs/${kbId}/document-list`) } catch { parseDocs.value = [] }
  if (prev && parseDocs.value.some(d => String(d.id) === String(prev))) {
    parseSelDoc.value = prev
  } else {
    parseSelDoc.value = ''
    parseFileName.value = ''; parseFileB64.value = ''; parseFileSize.value = 0
  }
}
async function onParseKbChange() {
  parseSelDoc.value = ''
  parseFileName.value = ''; parseFileB64.value = ''; parseFileSize.value = 0
  parseDocs.value = []
  if (!parseSelKb.value) return
  await parseLoadDocsForKb(parseSelKb.value)
}
async function onParseDocChange() {
  parseFileName.value = ''; parseFileB64.value = ''; parseFileSize.value = 0
  parseResult.value = null
  if (!parseSelDoc.value) return
  parseDocLoading.value = true
  try {
    // 下载原文件字节流，转 base64 喂给解析沙箱
    const resp = await fetch(`/api/documents/${parseSelDoc.value}/download`, { credentials: 'include' })
    if (!resp.ok) throw new Error('下载失败：' + resp.status)
    const blob = await resp.blob()
    const doc = parseDocs.value.find(d => String(d.id) === String(parseSelDoc.value))
    parseFileName.value = doc?.filename || 'document'
    parseFileSize.value = blob.size
    const reader = new FileReader()
    reader.onload = () => {
      const res = String(reader.result || '')
      parseFileB64.value = res.includes(',') ? res.slice(res.indexOf(',') + 1) : res
    }
    reader.onerror = () => { toast('读取文档失败', 'error'); parseFileB64.value = '' }
    reader.readAsDataURL(blob)
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally {
    parseDocLoading.value = false
  }
}

async function runParse() {
  if (!parseFileB64.value) { toast('请先选择测试文件', 'error'); return }
  parseRunning.value = true
  parseResult.value = null
  try {
    parseResult.value = await post('/api/chunk-dev/parse-run', {
      code: parseCode.value, filename: parseFileName.value, file_b64: parseFileB64.value,
    })
    if (!parseResult.value?.error && parseActiveMethod.value && !parseActiveMethod.value.builtin) {
      // 运行成功即视为当前代码可用（内存态；点保存才持久化）
      parseActiveMethod.value.code = parseCode.value
    }
  } catch (e) {
    parseResult.value = { text: '', page_spans: [], console: `[error] 请求失败：${e?.message || e}`, error: String(e) }
  } finally {
    parseRunning.value = false
  }
}

function openParseTypeEdit(m) {
  if (m.builtin || !canEditMethod(m)) return
  parseTypeEditId.value = parseTypeEditId.value === m.id ? '' : m.id
}
function setParseMethodType(m, t) {
  if (m.builtin) return
  m.types = t ? [t] : []
  persistParseMethods()
  parseTypeEditId.value = ''
  toast(t ? `已绑定 .${t} 文件类型` : '已设为支持全部文件类型', 'success')
}

const parseTransfer = ref(null)
const parseExportableMethods = computed(() => parseMethods.value.filter(m => !m.builtin))
function openParseExport() { parseTransfer.value?.openExport() }
function openParseImport() { parseTransfer.value?.openImport() }

async function applyParseImport({ chosen, groups: inGroups, strategy }) {
  const importTypes = m => {
    const raw = Array.isArray(m.types) ? m.types : (typeof m.types === 'string' ? [m.types] : [])
    return raw.length ? [String(raw[0])] : []
  }
  // 分组映射：同名复用，否则新建；只建被选中方法用到的组
  const usedGids = new Set(chosen.map(m => m.group_id || '').filter(Boolean))
  const gidMap = new Map()
  const newGroups = []
  for (const g of inGroups) {
    if (!usedGids.has(g.id)) continue
    const exist = parseGroups.value.find(x => x.name === g.name)
    if (exist) { gidMap.set(g.id, exist.id); continue }
    const ng = { id: uid('pg'), name: g.name, sort_order: g.sort_order || 0 }
    gidMap.set(g.id, ng.id); newGroups.push(ng)
  }
  for (const g of newGroups) parseGroups.value.push(g)
  if (newGroups.length) persistParseGroups()

  let base = Math.max(0, ...parseMethods.value.filter(m => !m.builtin).map(m => m.sortOrder || 0))
  const stats = { added: 0, skipped: 0, renamed: 0, overwritten: 0 }
  for (const m of chosen) {
    const gid = m.group_id ? (gidMap.get(m.group_id) || '') : ''
    const code = m.code || ''
    const existing = parseMethods.value.find(x => !x.builtin && x.name === m.name)

    if (existing && strategy === 'skip') { stats.skipped++; continue }
    if (existing && strategy === 'overwrite') {
      existing.code = code
      existing.types = importTypes(m)
      existing.groupId = gid
      existing.sortOrder = ++base
      if (parseActiveId.value === existing.id) parseCode.value = code
      stats.overwritten++; continue
    }
    let finalName = m.name
    if (existing && strategy === 'rename') {
      const taken = new Set(parseMethods.value.filter(x => !x.builtin).map(x => x.name))
      let n = 1
      while (taken.has(finalName)) { finalName = `${m.name} (导入${n > 1 ? n : ''})`; n++ }
      stats.renamed++
    }
    const nm = { id: uid('pm'), name: finalName, code, types: importTypes(m), builtin: false, groupId: gid, sortOrder: ++base }
    parseMethods.value.push(nm)
    stats.added++
  }
  persistParseMethods()
  const parts = []
  if (stats.added) parts.push(`新增 ${stats.added}`)
  if (stats.renamed) parts.push(`改名 ${stats.renamed}`)
  if (stats.overwritten) parts.push(`覆盖 ${stats.overwritten}`)
  if (stats.skipped) parts.push(`跳过 ${stats.skipped}`)
  if (newGroups.length) parts.push(`分组 ${newGroups.length}`)
  toast(`导入完成：${parts.join(' · ') || '无变化'}`, 'success')
}

  function resetActiveForScope() {
    const cur = parseActiveMethod.value
    if (cur && inScope(cur)) return
    const first = scopedParseMethods.value[0]
    parseActiveId.value = first ? first.id : ''
    if (first) parseCode.value = first.code || ''
  }
  onScopeReset(resetActiveForScope)

  return {
    parseMethods, parseGroups, scopedParseMethods, parseCodeReadOnly, parseActiveId, parseCode, parseActiveMethod,
    parseFileName, parseFileB64, parseFileSize, parseDragOver, parseFileInput, parseRunning, parseResult,
    parseSource, parseSelKb, parseSelDoc, parseDocs, parseDocLoading,
    parseSearchName, parseCollapsedGroups, editingParseGroupId, editingParseGroupName, editingParseId, editingParseName,
    parseMoveMenuId, parseTypeEditId, pendingDeleteParseMethod, pendingDeleteParseGroup,
    parseCodeLineCount, parseConsole, parseConsoleLines, parseResultText, parsePage, parsePageSize,
    parseResultLines, parseTotalPages, parsePagedLines, parsePagedText, parsePageFrom, parsePageTo,
    parseUngroupedKey, parseUngroupedMethods, parseMethodsOfGroup, parseGroupRealCount,
    parseIsGroupCollapsed, toggleParseGroup, parseRenderSections,
    loadParseMethods, persistParseMethods, setParseDefault, persistParseGroups,
    addParseGroup, commitParseGroupName, startEditParseGroup, requestDeleteParseGroup, doDeleteParseGroup,
    moveParseMethod, startEditParseName, commitParseName, selectParseMethod, addParseMethod,
    saveParseCode, requestDeleteParseMethod, doDeleteParseMethod,
    readParseFile, onParseFile, onParseDrop, switchParseToDoc, parseLoadDocsForKb, onParseKbChange, onParseDocChange,
    runParse, openParseTypeEdit, setParseMethodType,
    parseTransfer, parseExportableMethods, openParseExport, openParseImport, applyParseImport,
    resetActiveForScope,
  }
}
