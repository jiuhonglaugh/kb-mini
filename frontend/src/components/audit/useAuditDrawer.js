// 审计召回明细抽屉的状态与取数：打开 logId 时拉详情、Esc 关闭、锁定页面滚动
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { get } from '../../api'
import { fmtScore, channelLabelOf, channelClassOf, extractQuery, buildRerankNote } from './helpers'

export function useAuditDrawer(props, emit) {
  const loading = ref(false)
  const error = ref('')
  const log = ref(null)
  const snapshot = ref(null)
  const lowLine = ref(0.45)
  // 当前展开详情的片段（点击片段列表「详情」打开 RecallDetail）
  const detailItem = ref(null)
  const detailRank = ref(1)
  const detailRerank = ref(false)

  const items = computed(() => snapshot.value?.items || [])
  const snapshotRerank = computed(() => snapshot.value?.rerank || {})
  const snapshotRewrite = computed(() => snapshot.value?.rewrite || null)
  const reranked = computed(() => Number(log.value?.rerank || 0) === 1)
  const rewriteApplied = computed(() => !!snapshotRewrite.value?.applied)
  const isRecallAction = computed(() => ['retrieve', 'ask'].includes(log.value?.action || ''))
  const hasSnapshot = computed(() => snapshot.value !== null && snapshot.value !== undefined)

  const channelLabel = computed(() => channelLabelOf(log.value?.channel))
  const channelClass = computed(() => channelClassOf(log.value?.channel))

  const queryText = computed(() => extractQuery(log.value, snapshot.value))

  const fmt = fmtScore
  const fmtLine = computed(() => Number(lowLine.value || 0.45).toFixed(2))

  const rerankNote = computed(() => buildRerankNote({
    isRecallAction: isRecallAction.value,
    reranked: reranked.value,
    m: snapshotRerank.value,
    itemsCount: items.value.length,
    lowLineText: fmtLine.value,
  }))

  function openDetail(item, idx) {
    detailRank.value = idx + 1
    detailRerank.value = !!snapshotRerank.value.applied
    detailItem.value = item
  }

  async function fetchDetail() {
    if (!props.logId) return
    loading.value = true
    error.value = ''
    detailItem.value = null
    try {
      const d = await get(`/api/audit/logs/${props.logId}/detail`, { silent: true })
      log.value = d.log || null
      snapshot.value = d.snapshot || null
      lowLine.value = Number(d.low_line ?? 0.45)
    } catch (e) {
      log.value = null
      snapshot.value = null
      error.value = e?.message || '加载召回明细失败'
    } finally {
      loading.value = false
    }
  }

  function onKey(e) {
    if (e.key === 'Escape') emit('close')
  }

  watch(
    () => props.logId,
    (v) => {
      if (v) {
        document.body.style.overflow = 'hidden'
        fetchDetail()
      } else {
        document.body.style.overflow = ''
      }
    },
    { immediate: true },
  )

  onMounted(() => {
    window.addEventListener('keydown', onKey)
  })
  onBeforeUnmount(() => {
    window.removeEventListener('keydown', onKey)
    document.body.style.overflow = ''
  })

  return {
    loading, error, log, snapshot, lowLine,
    detailItem, detailRank, detailRerank, openDetail,
    items, snapshotRerank, snapshotRewrite, reranked, rewriteApplied, isRecallAction, hasSnapshot,
    channelLabel, channelClass, queryText, fmt, fmtLine, rerankNote,
    fetchDetail,
  }
}
