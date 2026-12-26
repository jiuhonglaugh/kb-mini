import { ref } from 'vue'
import { get } from '../../api'
import { scopeState } from '../../composables/useScope'

// 反馈页公共状态：时间窗口、当前空间下的概览汇总、知识库与差评原因字典、当前页签
export function useFeedbackCore() {
  const loading = ref(false)
  const days = ref(30)
  const summary = ref(null)
  const kbs = ref([])
  const reasons = ref([])
  // Tab：概览（有帮助率/趋势/原因）/ 差评工作台 / 调参建议；默认停在概览
  const tab = ref('overview')

  async function loadKbs() {
    try { kbs.value = await get('/api/kbs') || [] } catch { kbs.value = [] }
  }

  async function loadReasons() {
    try {
      const d = await get('/api/feedback/reasons')
      reasons.value = d?.items || []
    } catch { reasons.value = [] }
  }

  async function loadSummary() {
    summary.value = await get('/api/feedback/summary', { params: { days: days.value, scope: scopeState.scope } })
  }

  return { loading, days, summary, kbs, reasons, tab, loadKbs, loadReasons, loadSummary }
}
