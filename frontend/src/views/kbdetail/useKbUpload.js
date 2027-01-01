import { ref, onBeforeUnmount } from 'vue'
import { get, post, toast, askOptionConfirm, askConfirm } from '../../api'
import { uploadRejectReason } from '../../filetypes'

// 知识库详情：文件选择 / 拖拽 / 批量上传入库任务轮询与停止
export function useKbUpload(kbId, { loadDocs, reloadKb }) {
  const fileInput = ref(null)
  const dragging = ref(false)
  const uploading = ref(false)
  const task = ref(null)
  const stopping = ref(false)
  const pendingFiles = ref([])
  let pollTimer = null

  function triggerFile() { fileInput.value?.click() }
  function onFileChange(e) { addFiles(e.target.files); e.target.value = '' }
  function onDrop(e) { dragging.value = false; addFiles(e.dataTransfer.files) }

  // 选中/拖入文件时先逐个校验类型：不支持的直接拦下并说明原因，不加入待上传列表
  async function addFiles(fileList) {
    const files = [...(fileList || [])]
    if (!files.length) return
    const rejected = []
    const accepted = []
    for (const f of files) {
      const reason = await uploadRejectReason(f)
      if (reason) rejected.push({ name: f.name, reason })
      else accepted.push(f)
    }
    for (const f of accepted) pendingFiles.value.push(f)
    if (rejected.length) {
      const shown = rejected.slice(0, 3).map(r => `${r.name}（${r.reason}）`).join('；')
      toast(shown + (rejected.length > 3 ? ` 等共 ${rejected.length} 个文件` : ''), 'error', '文件类型不支持，已忽略')
    }
  }

  async function uploadBatch() {
    if (!pendingFiles.value.length) return
    const ans = await askOptionConfirm(
      `即将上传 ${pendingFiles.value.length} 个文件并切块入库。是否在切块前去除文档中的空行？`,
      '上传文件', '开始上传', '去除文档中的空行（合并连续空行，减少空白块）', false,
    )
    if (!ans.ok) return
    // 同名检测：库内已有同名文档，或本次选了多个同名文件 → 明确确认是否覆盖更新原文档
    const names = pendingFiles.value.map(f => f.name)
    const dupNames = [...new Set(names.filter((n, i) => names.indexOf(n) !== i))]
    let conflicts = []
    try {
      const r = await post(`/api/kbs/${kbId}/documents/name-conflicts`, { names: [...new Set(names)] }, { silent: true })
      conflicts = r?.conflicts || []
    } catch (e) {
      toast(e?.message || '同名文档检测失败，请稍后重试', 'error')
      return
    }
    const sameNames = [...new Set([...conflicts.map(c => c.filename), ...dupNames])]
    let overwrite = false
    if (sameNames.length) {
      const shown = sameNames.slice(0, 5).join('、') + (sameNames.length > 5 ? ` 等 ${sameNames.length} 个` : '')
      const go = await askConfirm(
        `检测到同名文档：${shown}。覆盖更新会替换原文档内容并重新切块向量化，文档 ID、历史问答来源与评测引用保持不变。不覆盖请点取消，先在列表中删除原文档或重命名文件后再上传。`,
        '存在同名文档', '覆盖更新并上传', false,
      )
      if (!go) { toast('已取消上传，未创建任何文档', 'info'); return }
      overwrite = true
    }
    uploading.value = true
    task.value = null
    const form = new FormData()
    for (const f of pendingFiles.value) form.append('files', f)
    form.append('remove_blank_lines', ans.checked ? '1' : '0')
    form.append('overwrite', overwrite ? '1' : '0')
    try {
      const res = await post(`/api/kbs/${kbId}/documents/batch`, form)
      pollTask(res.task_id)
      toast(`已开始上传 ${res.total_files} 个文件`, 'success')
    } catch {
      uploading.value = false
    }
  }

  function pollTask(taskId) {
    clearInterval(pollTimer)
    pollTimer = setInterval(async () => {
      try {
        const t = await get(`/api/tasks/${taskId}`, { silent: true })
        task.value = t
        if (t.status === 'done' || t.status === 'failed' || t.status === 'cancelled') {
          clearInterval(pollTimer)
          setTimeout(async () => {
            uploading.value = false
            stopping.value = false
            // 取消时保留未处理文件，方便重新上传；完成/失败时清空
            if (t.status !== 'cancelled') pendingFiles.value = []
            await loadDocs()
            await reloadKb()
            const okCount = (t.results || []).filter(r => r.status === 'ok').length
            const failCount = (t.results || []).filter(r => r.status === 'failed').length
            const allFailed = t.status === 'failed' || (t.status === 'done' && okCount === 0 && failCount > 0)
            toast(
              t.message || '处理完成',
              allFailed ? 'error' : (t.status === 'cancelled' ? 'info' : 'success'),
              allFailed ? '上传未完成' : (t.status === 'cancelled' ? '已停止' : '上传完成'),
            )
          }, 600)
        }
      } catch {
        clearInterval(pollTimer)
        uploading.value = false
        stopping.value = false
      }
    }, 500)
  }

  async function stopTask() {
    if (!task.value?.id || stopping.value) return
    stopping.value = true
    try {
      await post(`/api/tasks/${task.value.id}/cancel`, {})
      toast('已发送停止请求，正在收尾…', 'info')
    } catch (e) {
      stopping.value = false
      /* 失败原因已由 api 层统一提示（含标题） */
    }
  }

  // ZIP 弹窗提交成功后由外壳调用：进入同一套任务进度与轮询
  function startZipImport(res) {
    uploading.value = true
    task.value = null
    pollTask(res.task_id)
    toast(`已开始导入 ${res.total_files} 个文档${res.skipped?.length ? `，跳过 ${res.skipped.length} 个` : ''}`, 'success')
  }

  onBeforeUnmount(() => clearInterval(pollTimer))

  return {
    fileInput, dragging, uploading, task, stopping, pendingFiles,
    triggerFile, onFileChange, onDrop, uploadBatch, pollTask, stopTask, startZipImport,
  }
}
