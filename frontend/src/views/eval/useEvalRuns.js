import { ref, reactive, computed, nextTick } from 'vue'
import { get, post, del, toast, askConfirm } from '../../api'
import { buildMetricRows, modeLabel } from './helpers'

// 评测运行：运行参数表单与默认值来源、发起评测、加载 / 删除运行结果、逐题展开与片段详情
export function useEvalRuns(base, ds, resultCardRef) {
  const { kbs, embProfiles, rerankProfiles, teamRerankGroups } = base
  const { currentDs, refreshDatasets } = ds

  const currentRun = ref(null)
  const loadingRun = ref(false)
  const running = ref(false)
  const expandedCase = ref(null)
  const detailItem = ref(null)
  const detailRank = ref(1)
  const detailRerank = ref(false)

  const runForm = reactive({
    mode: 'ab', top_k: 5, threshold: 0, hybrid: true,
    embed_profile_id: '', rerank_profile_id: '',
  })
  // 本次评测表单里手动改过的项（未改的项沿用 /api/config 给的默认值并标注来源）
  const touched = reactive({ top_k: false, threshold: false, hybrid: false })
  const cfgDefaults = reactive({
    top_k: 5, threshold: 0, hybrid: true,
    src: { top_k: 'system', threshold: 'system', hybrid: 'system' },
  })

  function applyConfigDefaults(cfg) {
    cfgDefaults.top_k = Number(cfg.default_top_k ?? 5)
    cfgDefaults.threshold = Number(cfg.default_threshold ?? 0)
    cfgDefaults.hybrid = cfg.hybrid_enabled !== false
    cfgDefaults.src = cfg.defaults_source || { top_k: 'system', threshold: 'system', hybrid: 'system' }
    if (!touched.top_k) runForm.top_k = cfgDefaults.top_k
    if (!touched.threshold) runForm.threshold = cfgDefaults.threshold
    if (!touched.hybrid) runForm.hybrid = cfgDefaults.hybrid
  }

  async function loadRunDefaults() {
    try {
      const cfg = await get('/api/config', { silent: true })
      applyConfigDefaults(cfg || {})
    } catch { /* 默认值拿不到时用表单自带值 */ }
  }

  function profileName(list, id) {
    const hit = (list || []).find(p => String(p.id) === String(id))
    return hit ? hit.name : ''
  }
  const runKb = computed(() => kbs.value.find(k => k.id === currentDs.value?.kb_id) || null)
  // 「本次生效参数」提示条：值 + 来源（本页调整 / 库级 / 个人设置 / 系统默认）
  const runParams = computed(() => {
    const kb = runKb.value
    const out = [
      { label: '评测模式', value: modeLabel(runForm.mode), source: 'form' },
      { label: 'Top-K', value: String(runForm.top_k), source: touched.top_k ? 'form' : cfgDefaults.src.top_k },
      { label: '相似度阈值', value: String(runForm.threshold), source: touched.threshold ? 'form' : cfgDefaults.src.threshold },
      { label: '混合检索', value: runForm.hybrid ? '开' : '关', source: touched.hybrid ? 'form' : cfgDefaults.src.hybrid },
    ]
    if (runForm.embed_profile_id) {
      out.push({ label: '向量化接口', value: profileName(embProfiles.value, runForm.embed_profile_id) || `#${runForm.embed_profile_id}`, source: 'form' })
    } else {
      out.push({ label: '向量化接口', value: kb?.embed_profile_name ? `${kb.embed_profile_name}（库绑定）` : '各库自身绑定', source: 'kb' })
    }
    if (runForm.rerank_profile_id) {
      const pool = [...rerankProfiles.value, ...teamRerankGroups.value.flatMap(g => g.profiles)]
      out.push({ label: '重排接口', value: profileName(pool, runForm.rerank_profile_id) || `#${runForm.rerank_profile_id}`, source: 'form' })
    } else if (runForm.mode === 'recall') {
      out.push({ label: '重排接口', value: '未启用（仅未重排基线）', source: 'form' })
    } else if (kb?.rerank_profile_name) {
      out.push({ label: '重排接口', value: kb.rerank_profile_name, source: 'kb' })
    } else {
      out.push({ label: '重排接口', value: '自动（团队默认 → 个人默认）', source: 'system' })
    }
    if (kb && runForm.mode !== 'recall') {
      if (kb.rerank_candidate_multiplier) out.push({ label: '候选池倍率', value: `×${kb.rerank_candidate_multiplier}`, source: 'kb' })
      if (kb.rerank_min_score !== null && kb.rerank_min_score !== undefined && kb.rerank_min_score >= 0) {
        out.push({ label: '精排过滤线', value: String(kb.rerank_min_score), source: 'kb' })
      }
    }
    return out
  })

  const metricRows = computed(() => buildMetricRows(currentRun.value?.metrics || {}))

  const verdictClass = computed(() => {
    const d = currentRun.value?.metrics?.delta
    if (!d) return ''
    return d.improved > d.regressed ? 'ok' : d.regressed > d.improved ? 'warn' : ''
  })

  // 切换评测集后：自动载入最近一次运行结果（无运行则清空结果）
  async function onDatasetSelected(d) {
    expandedCase.value = null
    if (!d) { currentRun.value = null; return }
    if (d.recent_runs && d.recent_runs.length) {
      await loadRun(d.recent_runs[0].id, false)
    } else {
      currentRun.value = null
    }
  }

  async function loadRun(id, scroll = false) {
    if (loadingRun.value) return
    loadingRun.value = true
    try {
      const r = await get(`/api/eval/runs/${id}`)
      const same = currentRun.value && currentRun.value.id === r.id
      currentRun.value = r
      expandedCase.value = null
      if (scroll) {
        await nextTick()
        resultCardRef.value?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })
        if (same) toast(`当前已显示评测结果 #${r.id}`, 'info')
      }
    } finally {
      loadingRun.value = false
    }
  }

  async function startRun() {
    if (!currentDs.value) return
    running.value = true
    try {
      const body = {
        mode: runForm.mode, top_k: Number(runForm.top_k),
        threshold: Number(runForm.threshold), hybrid: runForm.hybrid,
        embed_profile_id: runForm.embed_profile_id || null,
        rerank_profile_id: runForm.rerank_profile_id || null,
      }
      const r = await post(`/api/eval/datasets/${currentDs.value.id}/runs`, body)
      currentRun.value = r
      expandedCase.value = null
      toast('评测完成', 'success')
      await refreshDatasets(currentDs.value.id)
    } catch { /* api 已弹提示 */ }
    finally { running.value = false }
  }

  async function removeRun() {
    if (!currentRun.value) return
    if (!await askConfirm(`删除第 #${currentRun.value.id} 次评测记录？`, '删除记录')) return
    await del(`/api/eval/runs/${currentRun.value.id}`)
    toast('已删除', 'success')
    currentRun.value = null
    await refreshDatasets(currentDs.value.id)
  }

  function toggleExpand(id) {
    expandedCase.value = expandedCase.value === id ? null : id
  }
  function openDetail(hit, rank, rerank) {
    detailItem.value = hit
    detailRank.value = rank
    detailRerank.value = !!rerank
  }

  return {
    currentRun, loadingRun, running, expandedCase, detailItem, detailRank, detailRerank,
    runForm, touched, cfgDefaults, runKb, runParams, metricRows, verdictClass,
    loadRunDefaults, onDatasetSelected, loadRun, startRun, removeRun, toggleExpand, openDetail,
  }
}
