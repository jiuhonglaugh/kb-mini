import { ref, computed, reactive, onBeforeUnmount } from 'vue'
import { get, post, del, put, toast, askConfirm, errorTitle } from '../../api'
import { uploadRejectReason } from '../../filetypes'

// 知识库详情：库信息 / 库级与文档级权限 / 文档列表与筛选分页 / 勾选与批量操作 / 单文档更新与删除
export function useKbDocs(kbId, { onDocChanged, isReindexing } = {}) {
  const kb = ref(null)

  // 权限态：库级与逐文档有效权限（文档级 ACL 可能单独收紧/放宽）
  const kbAccess = ref(null)
  const docAccessMap = reactive({})
  const canEdit = computed(() => !!kbAccess.value?.can_edit)
  const canDownload = computed(() => !!kbAccess.value?.can_download)
  const canRead = computed(() => !!kbAccess.value?.can_read)
  function findDoc(id) { return docs.value.find(d => d.id === id) }
  function docCan(d, key) {
    if (!d) return false
    return docAccessMap[d.id] ? !!docAccessMap[d.id][key] : !!kbAccess.value?.[key]
  }
  async function loadAccess() {
    kbAccess.value = await get(`/api/kbs/${kbId}/effective-access`, { silent: true }).catch(() => null)
  }

  // 文档分页（默认 10 条/页）
  const docs = ref([])
  const docsTotal = ref(0)
  const docPage = ref(1)
  const docPageSize = ref(10)
  // 文档列表筛选：文件名关键词 + 处理状态（服务端过滤后再分页）
  const docQuery = ref('')
  const docStatus = ref('')
  const docFilterActive = computed(() => !!(docQuery.value.trim() || docStatus.value))
  let docQueryTimer = null

  // 文档多选与批量操作
  const selectedDocs = ref(new Set())
  const batchBusy = ref(false)
  const updatingDoc = ref(0)
  const updateInput = ref(null)
  let updateTarget = null
  function toggleDoc(id) {
    const next = new Set(selectedDocs.value)
    next.has(id) ? next.delete(id) : next.add(id)
    selectedDocs.value = next
  }
  const allDocsSelected = computed(() => docs.value.length > 0 && docs.value.every(d => selectedDocs.value.has(d.id)))
  function toggleAllDocs() {
    const next = new Set(selectedDocs.value)
    if (allDocsSelected.value) {
      docs.value.forEach(d => next.delete(d.id))
    } else {
      docs.value.forEach(d => next.add(d.id))
    }
    selectedDocs.value = next
  }
  function selectedDocIds() { return [...selectedDocs.value] }

  function applyDocFilter() {
    clearTimeout(docQueryTimer)
    docPage.value = 1
    loadDocs()
  }
  function onDocQueryInput() {
    clearTimeout(docQueryTimer)
    docQueryTimer = setTimeout(applyDocFilter, 320)
  }
  function clearDocFilter() {
    docQuery.value = ''
    docStatus.value = ''
    applyDocFilter()
  }

  async function reloadKb() {
    try { kb.value = await get(`/api/kbs/${kbId}`) } catch {}
  }

  async function loadDocs() {
    const params = { page: docPage.value, page_size: docPageSize.value }
    if (docQuery.value.trim()) params.keyword = docQuery.value.trim()
    if (docStatus.value) params.status = docStatus.value
    const qs = '?' + Object.entries(params).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&')
    const r = await get(`/api/kbs/${kbId}/documents${qs}`)
    docs.value = r.items || r
    docsTotal.value = r.total ?? r.length
    // 清掉已不在当前列表中的选中项
    const ids = new Set(docs.value.map(d => d.id))
    const next = new Set([...selectedDocs.value].filter(id => ids.has(id)))
    selectedDocs.value = next
    // 逐文档读取有效权限，准确反映文档级 ACL 的收紧/放宽
    await Promise.all(docs.value.map(async d => {
      try {
        docAccessMap[d.id] = await get(`/api/documents/${d.id}/effective-access`, { silent: true })
      } catch {
        delete docAccessMap[d.id]
      }
    }))
  }

  // keep-alive 缓存：首次进入与每次切回都刷新知识库信息、权限与文档列表
  async function reloadAll() {
    kb.value = await get(`/api/kbs/${kbId}`)
    await Promise.all([loadAccess(), loadDocs()])
  }

  // 用新文件覆盖更新文档内容（保留 doc_id）：历史问答来源、评测用例期望文档继续有效
  function pickUpdateDoc(d) {
    if (!canEdit.value || updatingDoc.value) return
    if (isReindexing?.(d.id)) { toast('文档正在重建索引，请稍后再更新', 'info'); return }
    updateTarget = d
    if (updateInput.value) { updateInput.value.value = ''; updateInput.value.click() }
  }
  async function onUpdatePicked(e) {
    const f = e.target?.files?.[0]
    const d = updateTarget
    updateTarget = null
    if (!f || !d) return
    // 更新内容也先校验类型：不支持的文件不上传，直接说明原因
    const bad = await uploadRejectReason(f)
    if (bad) { toast(`${f.name}（${bad}）`, 'error', '文件类型不支持'); return }
    if (!await askConfirm(
      `用「${f.name}」更新文档「${d.filename}」？\n将替换源文件并重新切块向量化；文档 ID 不变，历史问答的来源定位与评测用例的期望文档继续有效。`,
      '更新文档内容', '开始更新', false,
    )) return
    const fd = new FormData()
    fd.append('file', f)
    updatingDoc.value = d.id
    try {
      const r = await put(`/api/documents/${d.id}/content`, fd)
      toast(`已更新「${r?.filename || d.filename}」，切块 ${r?.chunk_count ?? 0} 个`, 'success')
      onDocChanged?.(d.id)
      await loadDocs()
    } catch { /* api 层已提示失败原因（失败时原内容与旧索引已保留） */ }
    finally { updatingDoc.value = 0 }
  }

  async function removeDoc(d) {
    if (!await askConfirm(`删除文档「${d.filename}」？该文档的切块与向量将一并移除。`, '删除文档')) return
    try {
      await del(`/api/documents/${d.id}`, { silent: true })
    } catch (e) {
      // 被评测用例引用：后端 409 给出引用数与替代建议，二次确认后强制删除
      if (e?.status !== 409) { toast(e?.message || '删除失败', 'error', errorTitle(e?.status)); return }
      if (!await askConfirm(e.message, '该文档被评测用例引用')) return
      try { await del(`/api/documents/${d.id}?force=1`) } catch { return }
    }
    onDocChanged?.(d.id)
    await loadDocs()
    toast('已删除', 'success')
  }

  async function batchDownload() {
    const ids = selectedDocIds()
    if (!ids.length) return
    batchBusy.value = true
    try {
      const resp = await fetch('/api/documents/batch-download', {
        method: 'POST', credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ids }),
      })
      if (!resp.ok) {
        let msg = '下载失败'
        try { const d = await resp.json(); msg = d.detail || msg } catch {}
        throw new Error(typeof msg === 'string' ? msg : '下载失败')
      }
      const blob = await resp.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url; a.download = 'kb_documents.zip'
      document.body.appendChild(a); a.click(); a.remove()
      URL.revokeObjectURL(url)
      toast(`已打包 ${ids.length} 个文档`, 'success')
    } catch (e) {
      /* 失败原因已由 api 层统一提示（含标题） */
    } finally { batchBusy.value = false }
  }

  async function batchDelete() {
    const ids = selectedDocIds()
    if (!ids.length) return
    if (!await askConfirm(`删除选中的 ${ids.length} 个文档？各文档的切块与向量将一并移除，此操作不可恢复。`, '批量删除')) return
    batchBusy.value = true
    try {
      let r
      try {
        r = await post('/api/documents/batch-delete', { ids }, { silent: true })
      } catch (e) {
        if (e?.status !== 409) { toast(e?.message || '删除失败', 'error', errorTitle(e?.status)); return }
        if (!await askConfirm(e.message, '部分文档被评测用例引用')) return
        try { r = await post('/api/documents/batch-delete?force=1', { ids }) } catch { return }
      }
      toast(r?.message || `已删除 ${ids.length} 个文档`, 'success')
      selectedDocs.value = new Set()
      ids.forEach(id => onDocChanged?.(id))
      await loadDocs()
    } finally { batchBusy.value = false }
  }

  onBeforeUnmount(() => clearTimeout(docQueryTimer))

  return {
    kb, kbAccess, docAccessMap, canEdit, canDownload, canRead, findDoc, docCan, loadAccess,
    docs, docsTotal, docPage, docPageSize, docQuery, docStatus, docFilterActive,
    selectedDocs, batchBusy, updatingDoc, updateInput, toggleDoc, allDocsSelected, toggleAllDocs, selectedDocIds,
    applyDocFilter, onDocQueryInput, clearDocFilter, reloadKb, loadDocs, reloadAll,
    pickUpdateDoc, onUpdatePicked, removeDoc, batchDownload, batchDelete,
  }
}
