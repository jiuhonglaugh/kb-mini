import { ref, computed } from 'vue'
import { get, post, toast, askConfirm } from '../../api'
import { scopeState } from '../../composables/useScope'
import { changeSummary } from './helpers'

// 调参建议：概览徽标 / 单库建议与调参应用记录 / 一键应用与撤销
export function useFeedbackTuning(core) {
  const { days } = core

  const tuningOverview = ref(null)
  const tuneOverviewLoading = ref(false)
  const tuningItems = computed(() => tuningOverview.value?.items || [])
  const tuningActionable = computed(() => tuningItems.value.reduce((n, it) => n + (it.suggestion_count || 0), 0))
  const tuneKbId = ref(0)
  const tune = ref(null)
  const tuneLoading = ref(false)
  const applying = ref('')
  const applications = ref([])
  const applyingRevert = ref(0)
  // 是否已加载过详情（当前空间/时间窗口内）：切到调参页签按需首次加载
  const detailLoaded = ref(false)

  // 只拉调参概览（轻量，用来给「调参建议」Tab 挂徽标，不必展开具体建议）
  async function loadTuningOverview() {
    tuningOverview.value = await get('/api/tuning', { params: { scope: scopeState.scope, days: days.value } })
    return tuningOverview.value
  }

  async function loadApplications(kbId) {
    try {
      const r = await get('/api/tuning/applications', { params: { kb_id: kbId }, silent: true })
      // 切库期间可能已经换了知识库，丢弃过期响应
      if (tuneKbId.value === kbId) applications.value = r.items || []
    } catch {
      if (tuneKbId.value === kbId) applications.value = []
    }
  }

  async function selectKb(kbId) {
    tuneKbId.value = kbId
    tuneLoading.value = true
    applications.value = []
    try {
      tune.value = await get(`/api/kbs/${kbId}/tuning`, { params: { days: days.value } })
    } catch {
      tune.value = null
    } finally {
      tuneLoading.value = false
    }
    loadApplications(kbId)
  }

  async function loadTuning() {
    tuneOverviewLoading.value = true
    try {
      const ov = await loadTuningOverview()
      const items = ov.items || []
      if (!items.length) { tuneKbId.value = 0; tune.value = null; return }
      const keep = items.find(i => i.kb_id === tuneKbId.value)
      await selectKb(keep ? keep.kb_id : items[0].kb_id)
      detailLoaded.value = true
    } finally {
      tuneOverviewLoading.value = false
    }
  }

  async function applySuggestion(s) {
    if (!tune.value || applying.value) return
    const ok = await askConfirm(
      `将为「${tune.value.kb_name}」应用建议：${s.suggested}。变更：${changeSummary(s.apply)}。修改即时生效，可随时在知识库设置中恢复。`,
      '应用调参建议', '确认应用', false,
    )
    if (!ok) return
    applying.value = s.code
    try {
      await post(`/api/kbs/${tune.value.kb_id}/tuning/apply`, { code: s.code, changes: s.apply })
      toast('已应用并生效', 'success')
    } catch { /* api 已弹提示（409 表示建议已变化） */ }
    finally { applying.value = '' }
    try { await loadTuning() } catch { /* ignore */ }
  }

  async function revertApplication(a) {
    if (applyingRevert.value) return
    const ok = await askConfirm(
      `将撤销 ${a.applied_at} 的这次调参应用，把本库的重排配置恢复为应用前的值。撤销后可继续观察/重新调参。`,
      '撤销调参应用', '确认撤销', false,
    )
    if (!ok) return
    applyingRevert.value = a.id
    try {
      await post(`/api/tuning/applications/${a.id}/revert`)
      toast('已撤销，配置恢复到应用前', 'success')
    } catch { /* api 已弹提示（409 表示配置之后又被改过） */ }
    finally { applyingRevert.value = 0 }
    try {
      await Promise.all([selectKb(tuneKbId.value), loadTuningOverview().catch(() => null)])
    } catch { /* ignore */ }
  }

  return {
    tuningOverview, tuneOverviewLoading, tuningItems, tuningActionable,
    tuneKbId, tune, tuneLoading, applying, applications, applyingRevert, detailLoaded,
    loadTuningOverview, selectKb, loadTuning, applySuggestion, revertApplication,
  }
}
