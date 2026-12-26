import { ref, reactive, computed, watch } from 'vue'
import { get, post, put, del, toast, askConfirm } from '../../api'

// 评测集列表与筛选：个人 / 团队类型过滤、当前评测集、可选用例文档、评测集新建 / 编辑 / 删除
export function useEvalDatasets(base, opts = {}) {
  const { kbs, docTree } = base

  const datasets = ref([])
  const currentDs = ref(null)
  // 知识库类型筛选：个人 / 团队（默认都勾选）；评测集按它默认检索范围所属的知识库类型归类
  const showPersonal = ref(true)
  const showTeam = ref(true)

  const personalKbs = computed(() => kbs.value.filter(k => !k.team_id && showPersonal.value))
  const teamKbs = computed(() => kbs.value.filter(k => k.team_id && showTeam.value))

  // 数据集归属类型：personal / team / cross（跨库或无法判定）
  function dsType(d) {
    if (!d) return 'cross'
    const ids = []
    if (Number(d.kb_id) > 0) ids.push(Number(d.kb_id))
    ;(d.kb_ids || []).forEach(x => { const n = Number(x); if (n > 0 && !ids.includes(n)) ids.push(n) })
    if (!ids.length) return 'cross'
    const types = new Set()
    for (const id of ids) {
      const k = base.kbById.value.get(id)
      if (!k) { types.add('unknown'); continue }
      types.add(k.team_id ? 'team' : 'personal')
    }
    if (types.size === 1 && types.has('personal')) return 'personal'
    if (types.size === 1 && types.has('team')) return 'team'
    return 'cross'
  }
  function dsTypeText(t) { return t === 'team' ? '团队' : t === 'personal' ? '个人' : '跨库' }
  function dsTypeVisible(d) {
    const t = dsType(d)
    if (t === 'personal') return showPersonal.value
    if (t === 'team') return showTeam.value
    return showPersonal.value || showTeam.value
  }
  const visibleDatasets = computed(() => datasets.value.filter(dsTypeVisible))

  // 取消某类后当前评测集被隐藏时，自动切到仍可见的第一个
  watch([showPersonal, showTeam], () => {
    if (currentDs.value && !dsTypeVisible(currentDs.value) && visibleDatasets.value.length) {
      selectDataset(visibleDatasets.value[0].id)
    }
  })

  // 用例弹窗可勾选的文档（按当前筛选的知识库类型）
  const pickableDocs = computed(() => docTree.value
    .filter(k => (k.team_id ? showTeam.value : showPersonal.value))
    .flatMap(k => k.docs.map(d => ({ ...d, kb_name: k.name, kb_type: k.team_id ? 'team' : 'personal' }))))

  async function refreshDatasets(selectId = null) {
    datasets.value = await get('/api/eval/datasets') || []
    const target = selectId || (currentDs.value && currentDs.value.id)
    if (target && datasets.value.some(d => d.id === target)) {
      await selectDataset(target)
    } else if (datasets.value.length) {
      await selectDataset(datasets.value[0].id)
    } else {
      currentDs.value = null
      await opts.onSelected?.(null)
    }
  }

  async function selectDataset(id) {
    currentDs.value = await get(`/api/eval/datasets/${id}`)
    await opts.onSelected?.(currentDs.value)
  }

  // 新建 / 编辑评测集弹窗
  const dsModal = ref(false)
  const dsForm = reactive({ id: null, name: '', description: '', kb_id: 0 })

  function openDsModal(ds = null) {
    Object.assign(dsForm, {
      id: ds ? ds.id : null,
      name: ds ? ds.name : '',
      description: ds ? (ds.description || '') : '',
      kb_id: ds ? ds.kb_id : 0,
    })
    dsModal.value = true
  }

  async function saveDataset() {
    try {
      if (dsForm.id) {
        await put(`/api/eval/datasets/${dsForm.id}`, { name: dsForm.name, description: dsForm.description, kb_id: Number(dsForm.kb_id) })
        toast('评测集已更新', 'success')
      } else {
        const r = await post('/api/eval/datasets', { name: dsForm.name, description: dsForm.description, kb_id: Number(dsForm.kb_id) })
        toast('评测集已创建', 'success')
        dsModal.value = false
        await refreshDatasets(r.id)
        return
      }
      dsModal.value = false
      await refreshDatasets(dsForm.id)
    } catch { /* api 已弹提示 */ }
  }

  async function removeDataset() {
    if (!currentDs.value) return
    if (!await askConfirm(`删除评测集「${currentDs.value.name}」及其全部用例与运行记录？此操作不可恢复。`, '删除评测集')) return
    await del(`/api/eval/datasets/${currentDs.value.id}`)
    toast('已删除', 'success')
    await refreshDatasets()
  }

  return {
    datasets, currentDs, showPersonal, showTeam, personalKbs, teamKbs, visibleDatasets,
    dsType, dsTypeText, pickableDocs, refreshDatasets, selectDataset,
    dsModal, dsForm, openDsModal, saveDataset, removeDataset,
  }
}
