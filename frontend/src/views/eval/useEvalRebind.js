import { ref, computed } from 'vue'
import { get, post, toast } from '../../api'

// 失效期望文档（文档被删后用例仍引用旧 doc_id）的检测与重绑
export function useEvalRebind(ds) {
  const { currentDs, refreshDatasets } = ds

  const staleRefs = ref({ items: [], total_refs: 0 })
  const rebindOpen = ref(false)
  const rebindChoice = ref({})
  const rebinding = ref(false)

  function rbKey(caseId, docId) { return `${caseId}:${docId}` }
  const rebindCount = computed(() => Object.values(rebindChoice.value).filter(v => Number(v) > 0).length)

  async function refreshStale() {
    try { staleRefs.value = await get('/api/eval/stale-doc-refs') || { items: [], total_refs: 0 } }
    catch { staleRefs.value = { items: [], total_refs: 0 } }
  }

  function openRebind() {
    const next = {}
    for (const it of staleRefs.value.items || []) {
      for (const ref of it.refs || []) {
        next[rbKey(it.case_id, ref.doc_id)] = Number(ref.suggest_doc_id || 0)
      }
    }
    rebindChoice.value = next
    rebindOpen.value = true
  }

  async function applyRebind() {
    const items = []
    for (const it of staleRefs.value.items || []) {
      for (const ref of it.refs || []) {
        const to = Number(rebindChoice.value[rbKey(it.case_id, ref.doc_id)] || 0)
        if (to > 0) items.push({ case_id: it.case_id, from_doc_id: ref.doc_id, to_doc_id: to })
      }
    }
    if (!items.length) return
    rebinding.value = true
    try {
      const r = await post('/api/eval/rebind-doc-refs', { items })
      toast(`已重绑 ${r.updated} 处期望文档引用`, 'success')
      rebindOpen.value = false
      await Promise.all([refreshStale(), refreshDatasets(currentDs.value && currentDs.value.id)])
    } catch (e) { /* api 层已提示 */ } finally { rebinding.value = false }
  }

  return { staleRefs, rebindOpen, rebindChoice, rebinding, rbKey, rebindCount, refreshStale, openRebind, applyRebind }
}
