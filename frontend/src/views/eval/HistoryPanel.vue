<template>
  <!-- 历史运行 -->
  <div class="card">
    <div class="section-title"><h3>🕘 历史运行</h3></div>
    <div class="table-scroll">
      <table class="case-table">
        <thead><tr><th>#</th><th>时间</th><th>模式</th><th>Top-K</th><th>未重排 Recall / MRR / nDCG</th><th>已重排 Recall / MRR / nDCG</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="r in currentDs.recent_runs" :key="r.id" :class="{ 'active-run': currentRun && currentRun.id === r.id }">
            <td class="muted">{{ r.id }}</td>
            <td>{{ fmtTime(r.created_at) }}</td>
            <td><span class="tag">{{ modeLabel(r.mode) }}</span></td>
            <td>{{ r.top_k }}</td>
            <td class="num muted">{{ r.metrics.recall ? triple(r.metrics.recall) : '—' }}</td>
            <td class="num">{{ r.metrics.rerank ? triple(r.metrics.rerank) : '—' }}</td>
            <td><button class="small ghost" @click="loadRun(r.id, true)">查看</button></td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { useEval } from './context'
import { fmtTime, modeLabel, triple } from './helpers'

const { currentDs, currentRun, loadRun } = useEval()
</script>

<style scoped>
.case-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.case-table th { text-align: left; padding: 10px 12px; background: var(--line-soft); color: var(--text-2); font-weight: 600; white-space: nowrap; }
.case-table td { padding: 10px 12px; border-bottom: 1px solid var(--line-soft); vertical-align: middle; }
.case-table td.num { font-variant-numeric: tabular-nums; }
.active-run { background: var(--primary-soft); }
</style>
