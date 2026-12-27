import { ref, reactive, computed } from 'vue'
import { useRouter } from 'vue-router'
import { get, post, toast } from '../../api'
import { scopeState } from '../../composables/useScope'

// 差评工作台：筛选与分页列表、反馈详情弹窗、标记/恢复处理、转为评测用例
export function useFeedbackWorkbench(core) {
  const router = useRouter()
  const { days } = core

  const filters = reactive({ rating: '-1', handled: 'all', cause: 'all', reason: '', kb_id: '', keyword: '', suspected: '' })
  const list = ref([])
  const total = ref(0)
  const page = ref(1)
  const pageSize = 20
  const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))

  // 反馈详情弹窗
  const detailFb = ref(null)

  // 转为评测用例弹窗
  const conv = reactive({
    open: false, fb: null, qa_id: 0, feedback_id: 0, query: '', kb_id: 0, dataset_id: 0,
    doc_ids: [], expected_kw: '', note: '', saving: false,
  })
  const convDocs = ref([])
  const myDatasets = ref([])
  const canConvert = computed(() =>
    conv.dataset_id > 0 && (conv.doc_ids.length > 0 || !!conv.expected_kw.trim())
  )

  // 人工改判弹窗（修正模型把库内问题误判为库外，或其它归因错误）
  const rc = reactive({ open: false, fb: null, rating: -1, reason: [], comment: '', saving: false })
  const canReclassify = computed(() => rc.rating === 1 || rc.reason.length > 0)

  function openReclassify(f) {
    Object.assign(rc, {
      open: true, fb: f, rating: f.rating === 1 ? 1 : -1,
      reason: [...(f.reason || [])], comment: f.comment || '', saving: false,
    })
  }
  function closeReclassify() { rc.open = false; rc.fb = null }
  function toggleRcReason(code) {
    const i = rc.reason.indexOf(code)
    if (i >= 0) rc.reason.splice(i, 1)
    else rc.reason.push(code)
  }
  async function doReclassify() {
    if (!rc.open || !rc.fb || rc.saving || !canReclassify.value) return
    rc.saving = true
    try {
      await post(`/api/feedback/${rc.fb.id}/reclassify`, {
        rating: rc.rating, reason: rc.reason.join(','), comment: rc.comment.trim(),
      })
      toast('已保存改判', 'success')
      closeReclassify()
      await Promise.all([loadList(page.value), core.loadSummary()])
    } catch { /* api 已弹提示 */ }
    finally { rc.saving = false }
  }

  // 库外待复核：进入/退出「只看 out_of_scope」，疑似误判（有命中却判库外）排最前
  function openOutReview() {
    const leaving = filters.reason === 'out_of_scope'
    Object.assign(filters, {
      rating: '-1', handled: 'all', cause: 'all', kb_id: '', keyword: '', suspected: '',
      reason: leaving ? '' : 'out_of_scope',
    })
    core.tab.value = 'work'
    return loadList(1)
  }
  function toggleSuspected(on) {
    filters.suspected = on ? '1' : ''
    return loadList(1)
  }
  function onReasonChange() {
    if (filters.reason !== 'out_of_scope') filters.suspected = ''
    return loadList(1)
  }

  async function loadList(p) {
    if (p) page.value = p
    const r = await get('/api/feedback', {
      params: {
        days: days.value, scope: scopeState.scope, page: page.value, page_size: pageSize,
        rating: filters.rating, handled: filters.handled, cause: filters.cause,
        reason: filters.reason || '', kb_id: filters.kb_id || '', keyword: filters.keyword || '',
        suspected: filters.suspected === '1' ? '1' : '',
      },
    })
    list.value = r.items || []
    total.value = r.total || 0
    if (r.page) page.value = r.page
  }

  function openFbDetail(f) { detailFb.value = f }

  function gotoHistory(f) {
    const id = f.qa_id
    detailFb.value = null
    router.push({ path: '/history', query: { qa: String(id) } })
  }

  async function toggleHandled(f) {
    const next = !f.handled
    try {
      await post(`/api/feedback/${f.id}/handled`, { handled: next })
      toast(next ? '已标记为已处理' : '已恢复为待处理', 'success')
      await Promise.all([loadList(page.value), core.loadSummary()])
    } catch { /* api 已弹提示 */ }
  }

  async function openConv(f) {
    Object.assign(conv, {
      open: true, fb: f, qa_id: f.qa_id || 0, feedback_id: f.id, query: f.query || '', kb_id: f.kb_id || 0,
      dataset_id: 0, doc_ids: [], expected_kw: '', note: '', saving: false,
    })
    convDocs.value = []
    try {
      const ds = await get('/api/eval/datasets')
      myDatasets.value = (ds || []).filter(d => !d.owner)
      if (myDatasets.value.length === 1) conv.dataset_id = myDatasets.value[0].id
    } catch { myDatasets.value = [] }
    if (f.kb_id && f.kb_can_open) {
      try {
        const docs = await get(`/api/kbs/${f.kb_id}/document-list`) || []
        // 只有弹窗还停留在同一条反馈上才回填文档
        if (conv.open && conv.fb && conv.fb.id === f.id) convDocs.value = docs
      } catch { convDocs.value = [] }
    }
  }

  function closeConv() { conv.open = false; conv.fb = null; convDocs.value = [] }

  async function doConvert() {
    if (!canConvert.value || conv.saving) return
    conv.saving = true
    try {
      const body = {
        feedback_id: conv.feedback_id,
        qa_id: conv.qa_id || null,
        dataset_id: Number(conv.dataset_id),
        expected_docs: conv.doc_ids.map(id => {
          const d = convDocs.value.find(x => x.id === id)
          return { doc_id: id, name: d ? d.filename : '' }
        }),
        expected_kw: conv.expected_kw.trim(),
        note: conv.note.trim(),
      }
      const r = await post('/api/eval/cases/from-feedback', body)
      toast(`已转为评测用例，放入评测集「${r.dataset_name || ('#' + r.dataset_id)}」`, 'success')
      closeConv()
      await Promise.all([loadList(page.value), core.loadSummary()])
    } catch { /* api 已弹提示 */ }
    finally { conv.saving = false }
  }

  return {
    filters, list, total, page, pageSize, totalPages,
    detailFb, conv, convDocs, myDatasets, canConvert,
    rc, canReclassify,
    loadList, openFbDetail, gotoHistory, toggleHandled, openConv, closeConv, doConvert,
    openOutReview, toggleSuspected, onReasonChange,
    openReclassify, closeReclassify, toggleRcReason, doReclassify,
  }
}
