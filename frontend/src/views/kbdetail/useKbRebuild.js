import { ref, reactive, onBeforeUnmount } from 'vue'
import { get, post, toast } from '../../api'
import { fileTypeOf } from '../../filetypes'

// 知识库详情：重建索引弹窗（按文件类型选切块/解析方法）、单文档与批量重建任务进度
export function useKbRebuild({ loadDocs, reloadKb, batchBusy, selectedDocs }) {
  // 重建弹窗
  const rebuildState = ref(null)   // { title, desc, ids?, singleDoc?, types: [...] }
  const rebuildMethodMap = reactive({})  // { 类型: '__kb__' | '__system__' | 方法id }
  const rebuildParseMap = reactive({})   // { 类型: '__kb__' | '__system__' | 解析方法id }
  const rebuildRemoveBlank = ref(false)
  const chunkMethods = ref([])
  const parseMethods = ref([])
  const rebuildLoading = ref(false)
  async function loadChunkMethods() {
    try { const r = await get('/api/chunk-methods'); chunkMethods.value = r?.methods || [] }
    catch { chunkMethods.value = [] }
    try { const r = await get('/api/parse-methods'); parseMethods.value = r?.methods || [] }
    catch { parseMethods.value = [] }
  }
  async function openRebuild(opts) {
    // 根据单文档或批量选中文档的文件名，推断本次涉及的文件类型（去重）
    const names = opts.singleDoc
      ? [opts.singleFileName || '']
      : (opts.fileNames || [])
    const types = [...new Set(names.map(fileTypeOf).filter(Boolean))]
    rebuildState.value = { ...opts, types }
    for (const t of Object.keys(rebuildMethodMap)) delete rebuildMethodMap[t]
    for (const t of Object.keys(rebuildParseMap)) delete rebuildParseMap[t]
    for (const t of types) { rebuildMethodMap[t] = '__kb__'; rebuildParseMap[t] = '__kb__' }
    rebuildRemoveBlank.value = false
    // 真正打开重建弹窗时才拉最新方法列表，保证联动（如刚在切块开发页新增的方法）可见
    rebuildLoading.value = true
    try { await loadChunkMethods() }
    finally { rebuildLoading.value = false }
  }
  function closeRebuild() { rebuildState.value = null }
  // 组装按类型指定的方法映射：'__kb__' 不传（走知识库配置），'__system__' 与具体方法 id 传入
  function rebuildMethodPayload() {
    const map = {}
    for (const [t, v] of Object.entries(rebuildMethodMap)) {
      if (v && v !== '__kb__') map[t] = v
    }
    return map
  }
  function rebuildParsePayload() {
    const map = {}
    for (const [t, v] of Object.entries(rebuildParseMap)) {
      if (v && v !== '__kb__') map[t] = v === '__system__' ? '__system__' : v
    }
    return map
  }

  // 重建进度：docId -> {running, progress}
  const reindexStatus = reactive({})
  const reindexTimers = {}

  function reindexDoc(d) {
    openRebuild({
      title: '重建索引',
      desc: `将按文件类型为「${d.filename}」选择切块方法，重新切分并向量化入库。`,
      singleDoc: d.id,
      singleFileName: d.filename,
    })
  }

  function openBatchRebuild(ids, fileNames) {
    openRebuild({
      title: '批量重建',
      desc: `按涉及的文件类型分别选择方法，重新切分选中的 ${ids.length} 个文档并向量化入库。`,
      ids,
      fileNames,
    })
  }

  async function confirmRebuild() {
    const st = rebuildState.value
    if (!st) return
    const methodMap = rebuildMethodPayload()
    const parseMap = rebuildParsePayload()
    const removeBlank = rebuildRemoveBlank.value
    closeRebuild()
    if (st.singleDoc) {
      const d = st.singleDoc
      try {
        const body = { remove_blank_lines: removeBlank, chunk_method_map: methodMap, parse_method_map: parseMap }
        const r = await post(`/api/documents/${d}/reindex-async`, body)
        const tid = r.task_id
        reindexStatus[d] = { running: true, progress: 0, taskId: tid, stopping: false }
        clearInterval(reindexTimers[d])
        reindexTimers[d] = setInterval(async () => {
          try {
            const t = await get(`/api/tasks/${tid}`, { silent: true })
            const running = t.status !== 'done' && t.status !== 'failed' && t.status !== 'cancelled'
            const prev = reindexStatus[d] || {}
            reindexStatus[d] = { running, progress: t.overall || 0, taskId: tid, stopping: t.cancel_requested ? true : (prev.stopping || false) }
            if (!running) {
              clearInterval(reindexTimers[d])
              setTimeout(async () => { await loadDocs(); await reloadKb() }, 400)
              const firstErr = (t.results || []).find(r => r.status === 'failed')?.error
              toast(t.message || (t.status === 'done' ? '重建完成' : '重建失败') + (firstErr ? `：${firstErr}` : ''), t.status === 'done' ? 'success' : (t.status === 'cancelled' ? 'info' : 'error'))
            }
          } catch {
            clearInterval(reindexTimers[d])
            reindexStatus[d] = { running: false, progress: 0 }
          }
        }, 400)
      } catch {
        toast('启动重建失败', 'error')
      }
    } else if (st.ids?.length) {
      const ids = st.ids
      batchBusy.value = true
      try {
        const body = { ids, remove_blank_lines: removeBlank, chunk_method_map: methodMap, parse_method_map: parseMap }
        const r = await post('/api/documents/batch-reindex', body)
        const tid = r.task_id
        ids.forEach(id => { reindexStatus[id] = { running: true, progress: 0, taskId: tid, stopping: false } })
        selectedDocs.value = new Set()
        clearInterval(reindexTimers['__batch'])
        reindexTimers['__batch'] = setInterval(async () => {
          try {
            const t = await get(`/api/tasks/${tid}`, { silent: true })
            const running = t.status !== 'done' && t.status !== 'failed' && t.status !== 'cancelled'
            const fps = t.file_progresses || {}
            ids.forEach(id => {
              const prev = reindexStatus[id] || {}
              reindexStatus[id] = {
                running, progress: fps[id] ?? (running ? 0 : 1), taskId: tid,
                stopping: t.cancel_requested ? true : (prev.stopping || false),
              }
            })
            if (!running) {
              clearInterval(reindexTimers['__batch'])
              setTimeout(async () => { await loadDocs(); await reloadKb() }, 400)
              const firstErr = (t.results || []).find(r => r.status === 'failed')?.error
              toast(t.message || (t.status === 'done' ? '批量重建完成' : '批量重建失败') + (firstErr ? `：${firstErr}` : ''), t.status === 'done' ? 'success' : (t.status === 'cancelled' ? 'info' : 'error'))
              batchBusy.value = false
            }
          } catch {
            clearInterval(reindexTimers['__batch'])
            ids.forEach(id => { reindexStatus[id] = { running: false, progress: 0 } })
            batchBusy.value = false
          }
        }, 500)
      } catch {
        toast('启动批量重建失败', 'error')
        batchBusy.value = false
      }
    }
  }

  async function stopReindex(docId) {
    const st = reindexStatus[docId]
    if (!st?.taskId || st.stopping) return
    reindexStatus[docId] = { ...st, stopping: true }
    try {
      await post(`/api/tasks/${st.taskId}/cancel`, {})
      toast('已发送停止请求，正在收尾…', 'info')
    } catch (e) {
      reindexStatus[docId] = { ...st, stopping: false }
      /* 失败原因已由 api 层统一提示（含标题） */
    }
  }

  onBeforeUnmount(() => Object.values(reindexTimers).forEach(clearInterval))

  return {
    rebuildState, rebuildMethodMap, rebuildParseMap, rebuildRemoveBlank, chunkMethods, parseMethods, rebuildLoading,
    loadChunkMethods, openRebuild, closeRebuild, reindexStatus, reindexDoc, openBatchRebuild, confirmRebuild, stopReindex,
  }
}
