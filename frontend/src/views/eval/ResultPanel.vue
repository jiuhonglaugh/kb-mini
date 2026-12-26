<template>
  <!-- 评测结果 -->
  <div ref="root" class="card result-card">
    <div class="section-title">
      <h3>📈 评测结果 <span class="muted">#{{ currentRun.id }} · {{ fmtTime(currentRun.created_at) }}</span></h3>
      <div class="row" style="gap:6px">
        <span class="tag">{{ modeLabel(currentRun.mode) }}</span>
        <span class="tag">Top-{{ currentRun.top_k }}</span>
        <span v-if="currentRun.rerank_model" class="tag rr">✨ {{ currentRun.rerank_model }}</span>
        <button class="small ghost" @click="removeRun">删除记录</button>
      </div>
    </div>

    <!-- 指标对比表 -->
    <div class="table-scroll">
      <table class="metrics-table">
        <thead>
          <tr>
            <th>指标</th>
            <th>未重排</th>
            <th>已重排</th>
            <th>变化</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in metricRows" :key="row.key">
            <td>
              <b>{{ row.label }}</b>
              <div class="hint">{{ row.desc }}</div>
            </td>
            <td class="num">{{ fmt(row.before) }}</td>
            <td class="num">{{ fmt(row.after) }}</td>
            <td class="num"><span :class="deltaClass(row.delta)" :title="row.suffix || ''">{{ deltaText(row.delta, row.suffix) }}</span></td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="currentRun.metrics.delta" class="verdict" :class="verdictClass">
      <span>
        <b>对比结论：</b>
        提升 {{ currentRun.metrics.delta.improved }} 题 · 持平 {{ currentRun.metrics.delta.same }} 题 ·
        下降 {{ currentRun.metrics.delta.regressed }} 题
      </span>
      <span v-if="currentRun.metrics.rerank" class="muted">
        重排生效 {{ currentRun.metrics.rerank.applied_cases }} / {{ currentRun.metrics.rerank.cases }} 题
      </span>
    </div>
    <div v-if="(currentRun.metrics.recall?.avg_low_count || 0) > 0 || (currentRun.metrics.rerank?.avg_low_count || 0) > 0" class="hint">
      低分参考线：未重排 0.45（融合分）/ 已重排 0.45（归一化精排分）；表中「平均低分数」为每题低于参考线的片段数均值。
    </div>

    <!-- 逐题对比 -->
    <h4 class="sub-head">逐题明细 <span class="muted">点击「片段对比」查看两轨命中与双分数/名次</span></h4>
    <div class="table-scroll">
      <table class="case-table">
        <thead>
          <tr>
            <th style="min-width:180px">问题 / 期望</th>
            <th>未重排 Recall / MRR / nDCG</th>
            <th>已重排 Recall / MRR / nDCG</th>
            <th>Δ Recall</th>
            <th>片段对比</th>
          </tr>
        </thead>
        <tbody>
          <template v-for="c in currentRun.cases" :key="c.case_id">
            <tr>
              <td>
                <div class="q-text">{{ c.query }}</div>
                <div class="hint">{{ c.expected }}</div>
              </td>
              <td class="num muted">{{ c.recall ? triple(c.recall) : '—' }}</td>
              <td class="num">{{ c.rerank ? triple(c.rerank) : '—' }}</td>
              <td class="num">
                <span v-if="c.recall && c.rerank" :class="deltaClass(c.rerank.recall_at_k - c.recall.recall_at_k)">
                  {{ signed(c.rerank.recall_at_k - c.recall.recall_at_k) }}
                </span>
                <span v-else class="muted">—</span>
              </td>
              <td>
                <button class="small ghost" @click="toggleExpand(c.case_id)">
                  {{ expandedCase === c.case_id ? '收起' : '片段对比' }}
                </button>
              </td>
            </tr>
            <tr v-if="expandedCase === c.case_id" class="expand-row">
              <td colspan="5">
                <div class="track-grid">
                  <div v-for="track in ['recall', 'rerank']" :key="track" class="track-col" v-show="c[track]">
                    <div class="track-head">
                      <b>{{ track === 'recall' ? '未重排（粗排分）' : '已重排（精排分）' }}</b>
                      <span class="tag" :class="track === 'rerank' ? 'rr' : ''">
                        {{ c[track] ? `耗时 ${c[track].elapsed_ms}ms` : '未运行' }}
                      </span>
                    </div>
                    <div v-if="c[track] && c[track].fallback_reason" class="warn-line">
                      ⚠ {{ c[track].fallback_reason }}
                    </div>
                    <RecallHits
                      v-if="c[track] && c[track].hits.length"
                      :items="c[track].hits"
                      :reranked="track === 'rerank'"
                      dense
                      clickable
                      :detail-button="false"
                      @select="(h, i) => openDetail(h, i + 1, track === 'rerank')"
                    />
                    <div v-if="!c[track] || !c[track].hits.length" class="hint">无命中片段</div>
                  </div>
                </div>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import RecallHits from '../../components/RecallHits.vue'
import { useEval } from './context'
import { fmt, deltaText, deltaClass, modeLabel, triple, signed, fmtTime } from './helpers'

const { currentRun, metricRows, verdictClass, expandedCase, toggleExpand, openDetail, removeRun } = useEval()

const root = ref(null)
// 供外壳在「历史运行 → 查看」后滚动到结果卡片顶部
function scrollIntoView(opts) { root.value?.scrollIntoView(opts) }
defineExpose({ scrollIntoView })
</script>

<style scoped>
.result-card { scroll-margin-top: 16px; }

/* 指标对比表 / 逐题对比表 */
.metrics-table, .case-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.metrics-table th, .case-table th { text-align: left; padding: 10px 12px; background: var(--line-soft); color: var(--text-2); font-weight: 600; white-space: nowrap; }
.metrics-table td, .case-table td { padding: 10px 12px; border-bottom: 1px solid var(--line-soft); vertical-align: middle; }
.metrics-table td.num, .case-table td.num { font-variant-numeric: tabular-nums; }
.up { color: var(--ok); font-weight: 650; }
.down { color: var(--danger); font-weight: 650; }
.flat { color: var(--muted); }

.verdict { margin-top: 12px; padding: 10px 14px; border-radius: var(--radius-sm); background: var(--primary-soft); display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; font-size: 13px; }
.verdict.ok { background: var(--ok-soft); color: #0b6f39; }
.verdict.warn { background: var(--warn-soft); color: #9a5400; }
.tag.rr { background: linear-gradient(135deg, #eef1ff, #f3e8ff); color: var(--primary); }
.sub-head { margin: 20px 0 10px; font-size: 14px; font-weight: 650; }
.sub-head .muted { font-weight: 400; font-size: 12px; margin-left: 6px; }
.q-text { font-weight: 550; }
.expand-row td { background: #fafbff; padding: 12px; }
.track-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.track-col { background: #fff; border: 1px solid var(--line); border-radius: var(--radius-sm); padding: 10px; }
.track-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; font-size: 13px; }
.warn-line { color: var(--warn); font-size: 12px; margin-bottom: 6px; }

@media (max-width: 1080px) {
  .track-grid { grid-template-columns: 1fr; }
}
</style>
