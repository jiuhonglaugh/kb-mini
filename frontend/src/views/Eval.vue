<template>
  <div class="eval-page">
    <div class="page-head">
      <h1><span class="ic-badge"><BarChart3 :size="18" /></span> 检索评测</h1>
      <p>用固定问题集对比「未重排」与「已重排」的 Recall@K、MRR、nDCG，让调参与换模型有据可依。</p>
    </div>

    <div class="eval-grid">
      <!-- 左栏：评测集列表 -->
      <DatasetList />

      <!-- 右栏：详情 -->
      <div class="eval-main">
        <!-- 失效期望文档重绑提示（只出现在有文档被删、用例仍引用旧 doc_id 时） -->
        <div v-if="staleRefs.total_refs" class="card stale-banner">
          <div class="row stale-row">
            <div>
              <b>⚠ 有 {{ staleRefs.total_refs }} 处用例的期望文档已失效</b>
              <div class="hint" style="margin-top:3px">
                原文档已被删除或重建换了 ID，这些「期望命中文档」在评测里永远命不中；若库里有同名文档，可一键重绑到新文档（保留用例其它判据）。
              </div>
            </div>
            <span class="spacer"></span>
            <button class="small primary" @click="openRebind">查看并重绑</button>
          </div>
        </div>

        <div v-if="!currentDs" class="card">
          <div class="empty">
            <div class="emoji">📊</div>
            从左侧选择评测集，或新建一个开始评测
            <div class="hint" style="margin-top:8px">
              评测运行不写入「历史记录」和「检索审计」，不会污染真实使用数据。
            </div>
            <div class="empty-actions">
              <button class="primary small" @click="openDsModal()">＋ 新建评测集</button>
            </div>
          </div>
        </div>

        <template v-else>
          <!-- 评测集信息 -->
          <DatasetInfo />
          <!-- 运行参数 -->
          <RunPanel />
          <!-- 评测结果 -->
          <ResultPanel v-if="currentRun" ref="resultCardRef" />
          <!-- 用例管理 -->
          <CasesPanel />
          <!-- 历史运行 -->
          <HistoryPanel v-if="currentDs.recent_runs && currentDs.recent_runs.length" />
        </template>
      </div>
    </div>

    <DatasetModal />
    <CaseModal />
    <RebindModal />

    <!-- 片段详情（复用测试问答的详情弹层，含重排前后分数与名次） -->
    <RecallDetail
      v-if="detailItem"
      :item="detailItem"
      :rank="detailRank"
      :rerank="detailRerank"
      @close="detailItem = null"
    />
  </div>
</template>

<script setup>
import { ref, provide, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { BarChart3 } from 'lucide-vue-next'
import RecallDetail from '../components/RecallDetail.vue'
import { EVAL_KEY } from './eval/context'
import { useEvalBase } from './eval/useEvalBase'
import { useEvalDatasets } from './eval/useEvalDatasets'
import { useEvalRuns } from './eval/useEvalRuns'
import { useEvalCases } from './eval/useEvalCases'
import { useEvalRebind } from './eval/useEvalRebind'
import DatasetList from './eval/DatasetList.vue'
import DatasetInfo from './eval/DatasetInfo.vue'
import RunPanel from './eval/RunPanel.vue'
import ResultPanel from './eval/ResultPanel.vue'
import CasesPanel from './eval/CasesPanel.vue'
import HistoryPanel from './eval/HistoryPanel.vue'
import DatasetModal from './eval/DatasetModal.vue'
import CaseModal from './eval/CaseModal.vue'
import RebindModal from './eval/RebindModal.vue'

const route = useRoute()

const base = useEvalBase()
// 评测集切换后由 runs.onDatasetSelected 自动载入最近一次运行结果
const ds = useEvalDatasets(base, { onSelected: (d) => runs.onDatasetSelected(d) })
const resultCardRef = ref(null)
const runs = useEvalRuns(base, ds, resultCardRef)
const cases = useEvalCases(ds)
const rebind = useEvalRebind(ds)

provide(EVAL_KEY, { ...base, ...ds, ...runs, ...cases, ...rebind })

const { currentDs, openDsModal } = ds
const { currentRun, detailItem, detailRank, detailRerank } = runs
const { staleRefs, openRebind } = rebind

onMounted(async () => {
  // 支持 /eval?dataset=ID 直达（反馈工作台转入用例、调参建议跳转时使用）
  const want = Number(route.query.dataset || 0) || null
  await Promise.all([base.loadBase(), runs.loadRunDefaults(), ds.refreshDatasets(want).catch(() => {}), rebind.refreshStale()])
})
</script>

<style scoped>
.eval-grid { display: grid; grid-template-columns: 270px minmax(0, 1fr); gap: 18px; align-items: start; }
.stale-banner { border: 1px solid #f0d49a; background: var(--warn-soft); margin-bottom: 14px; }
.stale-row { align-items: flex-start; gap: 12px; flex-wrap: wrap; }

@media (max-width: 1080px) {
  .eval-grid { grid-template-columns: 1fr; }
}
</style>
