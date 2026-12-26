import { ref } from 'vue'
import { get, put, toast } from '../../api'
import { q } from './context'

// 知识库详情右栏：切块预览（分页 / 编辑保存）/ 源文档预览 / 切块定位弹窗
export function useKbPreview({ docs }) {
  // 切块分页（默认 5 条/页）
  const chunks = ref([])
  const chunksTotal = ref(0)
  const chunkPage = ref(1)
  const chunkPageSize = ref(5)
  const currentDoc = ref('')
  const activeDocId = ref(null)

  // 预览区类型：'' | 'chunks' | 'source'
  const previewType = ref('')
  const sourceDoc = ref(null)
  const sourceFocus = ref(null)
  const previewPageSize = ref(200)  // 源文档预览每页行数（大文件分页）

  // 切块定位弹窗：定位到原文时弹窗显示，不切换切块预览区，关闭后保留切块状态
  const locateModalOpen = ref(false)
  const locateDoc = ref(null)
  const locateFocus = ref(null)
  function openLocate(d, c) {
    locateDoc.value = d
    locateFocus.value = {
      char_start: c.char_start ?? -1,
      char_end: c.char_end ?? -1,
      page: c.page ?? 0,
      heading_path: c.heading_path || '',
      content: c.content,
      active: true,
    }
    locateModalOpen.value = true
  }
  function closeLocate() { locateModalOpen.value = false }

  async function loadChunks() {
    const r = await get(`/api/documents/${activeDocId.value}/chunks${q({ page: chunkPage.value, page_size: chunkPageSize.value })}`)
    chunks.value = r.items || r
    chunksTotal.value = r.total ?? r.length
  }
  async function viewChunks(d) {
    currentDoc.value = d.filename
    activeDocId.value = d.id
    chunkPage.value = 1
    previewType.value = 'chunks'
    await loadChunks()
  }
  async function saveChunk(c) {
    await put(`/api/chunks/${c.id}`, { content: c.content })
    toast('已保存并重新向量化', 'success')
  }
  function viewSource(d) {
    sourceDoc.value = d
    sourceFocus.value = null
    activeDocId.value = d.id
    previewType.value = 'source'
  }
  function locateChunk(c) {
    const d = docs.value.find(x => x.id === activeDocId.value)
      || { id: activeDocId.value, filename: currentDoc.value }
    openLocate(d, c)
  }

  function clearPreview() {
    previewType.value = ''
    sourceFocus.value = null
  }
  // 文档被更新/删除后，若右栏或定位弹窗正在展示它则关闭
  function clearIfShowing(id) {
    if (activeDocId.value === id || locateDoc.value?.id === id) clearPreview()
  }

  return {
    chunks, chunksTotal, chunkPage, chunkPageSize, currentDoc, activeDocId,
    previewType, sourceDoc, sourceFocus, previewPageSize,
    locateModalOpen, locateDoc, locateFocus, openLocate, closeLocate,
    loadChunks, viewChunks, saveChunk, viewSource, locateChunk, clearPreview, clearIfShowing,
  }
}
