<template>
  <div v-if="summary">
    <div class="ov-grid">
      <div class="ov-card hl">
        <div class="ov-label">有帮助率</div>
        <div class="ov-num" :class="{ low: rateLow }">{{ pct(summary.helpful_rate) }}</div>
        <div class="ov-sub">{{ summary.total ? `共 ${summary.total} 条反馈` : '暂无反馈样本' }}</div>
      </div>
      <div class="ov-card">
        <div class="ov-label">好评</div>
        <div class="ov-num ok">{{ summary.up }}</div>
        <div class="ov-sub">未重排 {{ pct(summary.by_track?.plain?.helpful_rate) }} · 已重排 {{ pct(summary.by_track?.rerank?.helpful_rate) }}</div>
      </div>
      <div class="ov-card">
        <div class="ov-label">差评</div>
        <div class="ov-num bad">{{ summary.down }}</div>
        <div class="ov-sub">{{ summary.down_unhandled ? `其中 ${summary.down_unhandled} 条待处理` : '已全部处理' }}</div>
        <div v-if="summary.out_of_scope" class="ov-sub out-line">
          <button class="out-link" title="库外问题不计入差评率，点击进入「库外待复核」" @click="openOutReview">
            另 {{ summary.out_of_scope }} 条库外待复核<template v-if="summary.out_of_scope_suspect"> · 疑似误判 {{ summary.out_of_scope_suspect }} 条</template>
          </button>
        </div>
      </div>
      <div class="ov-card">
        <div class="ov-label">差评归因</div>
        <div class="ov-break">
          <span><em class="dotc nohit"></em>无命中 <b>{{ summary.down_breakdown?.no_hit ?? 0 }}</b></span>
          <span><em class="dotc low"></em>低于参考线 <b>{{ summary.down_breakdown?.low_score ?? 0 }}</b></span>
          <span><em class="dotc norm"></em>命中但答不好 <b>{{ summary.down_breakdown?.normal ?? 0 }}</b></span>
        </div>
        <div class="ov-sub">按差评写入时的命中快照归因</div>
      </div>
    </div>

    <div class="chart-grid">
      <div class="card">
        <div class="section-title">
          <h3>📉 每日反馈趋势 <span class="muted">好评 / 差评条数</span></h3>
        </div>
        <div ref="trendEl" class="trend-box"></div>
      </div>
      <div class="card">
        <div class="section-title">
          <h3>🏷 差评原因分布</h3>
          <span class="muted" style="font-size:12px">共 {{ summary.down }} 条差评</span>
        </div>
        <div v-if="summary.by_reason && summary.by_reason.length" class="reason-bars">
          <div v-for="r in summary.by_reason" :key="r.code" class="reason-row">
            <span class="reason-name">{{ r.label }}</span>
            <div class="reason-track"><div class="reason-fill" :style="{ width: Math.max(4, Math.round((r.ratio || 0) * 100)) + '%' }"></div></div>
            <span class="reason-num">{{ r.count }} <em>{{ Math.round((r.ratio || 0) * 100) }}%</em></span>
          </div>
        </div>
        <div v-else class="empty-mini">窗口内暂无差评</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onActivated, nextTick } from 'vue'
import { useFb } from './context'
import { pct } from '../../utils/format'
import { useEchartGroup, useAutoResize } from '../../composables/useEcharts'

const { summary, openOutReview } = useFb()
const trendEl = ref(null)
const { mount, disposeAll, resize } = useEchartGroup()

const rateLow = computed(() => {
  const s = summary.value
  return !!s && s.total > 0 && s.helpful_rate !== null && s.helpful_rate < 0.6
})

// 每日反馈趋势（好评 / 差评堆叠柱）
function buildTrendOption(s) {
  const tr = s.trend || []
  const labels = tr.map(t => String(t.date || '').slice(5))
  const hasData = tr.some(t => t.up > 0 || t.down > 0)
  return {
    grid: { left: 4, right: 8, top: 28, bottom: 2, containLabel: true },
    tooltip: {
      trigger: 'axis', confine: true, axisPointer: { type: 'shadow' },
      backgroundColor: 'rgba(255,255,255,.98)', borderColor: '#eef0f6', borderWidth: 1,
      padding: [8, 12], extraCssText: 'box-shadow:0 8px 24px rgba(20,30,60,.16);border-radius:10px;',
      textStyle: { color: '#1e2433', fontSize: 12 },
      formatter: function (ps) {
        if (!ps || !ps.length) return ''
        let html = `<div style="font-weight:600;margin-bottom:5px;color:#1e2433">${ps[0].axisValue || ''}</div>`
        let any = false
        ps.forEach(function (p) {
          if (!p.value) return
          any = true
          html += `<div style="display:flex;align-items:center;gap:8px;margin:3px 0;color:#5b6478">` +
            `<span style="width:8px;height:8px;border-radius:50%;background:${p.color};flex-shrink:0"></span>` +
            `<span style="flex:1">${p.seriesName}</span>` +
            `<b style="color:#1e2433;margin-left:14px">${p.value}</b></div>`
        })
        return any ? html : `<div style="color:#5b6478">无反馈</div>`
      },
    },
    legend: { data: ['好评', '差评'], top: 0, right: 0, itemWidth: 10, itemHeight: 10, textStyle: { color: '#5b6478', fontSize: 11 } },
    xAxis: {
      type: 'category', data: labels,
      axisLine: { lineStyle: { color: '#eef0f6' } },
      axisLabel: { color: '#5b6478', fontSize: 10, interval: labels.length > 14 ? 2 : 1 },
      axisTick: { show: false },
    },
    yAxis: { type: 'value', minInterval: 1, splitLine: { lineStyle: { color: '#eef0f6', type: 'dashed' } }, axisLabel: { color: '#5b6478', fontSize: 10 } },
    series: hasData ? [
      { name: '好评', type: 'bar', stack: 'fb', data: tr.map(t => t.up), itemStyle: { color: '#12a150' }, barMaxWidth: 18 },
      { name: '差评', type: 'bar', stack: 'fb', data: tr.map(t => t.down), itemStyle: { color: '#e5484d', borderRadius: [2, 2, 0, 0] }, barMaxWidth: 18 },
    ] : [],
    graphic: hasData ? [] : [{ type: 'text', left: 'center', top: 'middle', style: { text: `近 ${s.days} 天暂无反馈`, fill: '#b8bfcc', fontSize: 12 } }],
  }
}

function renderTrend() {
  if (!trendEl.value || !summary.value) return
  mount('trend', trendEl.value, buildTrendOption(summary.value))
}

watch(summary, async () => { await nextTick(); renderTrend() })
onMounted(() => { nextTick(renderTrend) })
onActivated(() => { nextTick(() => resize()) })
useAutoResize(resize, disposeAll)
</script>

<style scoped>
/* 概览指标卡 */
.ov-grid { display: grid; grid-template-columns: 1.05fr 1fr 1fr 1.5fr; gap: 14px; margin-bottom: 16px; }
.ov-card { background: var(--card); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); padding: 15px 17px; min-width: 0; }
.ov-card.hl { background: linear-gradient(135deg, #f5f6ff, #fbf7ff); border-color: #ddd9fb; }
.ov-label { font-size: 12px; color: var(--muted); margin-bottom: 4px; }
.ov-num { font-size: 28px; font-weight: 750; line-height: 1.15; color: var(--text); }
.ov-num.ok { color: var(--ok); }
.ov-num.bad { color: var(--danger); }
.ov-num.low { color: var(--danger); }
.ov-sub { font-size: 11.5px; color: var(--muted); margin-top: 5px; line-height: 1.5; }
.out-line { margin-top: 3px; }
.out-link { border: none; background: transparent; padding: 0; font-size: 11.5px; color: var(--primary); cursor: pointer; }
.out-link:hover { text-decoration: underline; }
.ov-break { display: flex; flex-direction: column; gap: 3px; font-size: 12.5px; color: var(--text-2); margin-top: 2px; }
.ov-break span { display: flex; align-items: center; gap: 6px; }
.ov-break b { margin-left: auto; color: var(--text); font-size: 13.5px; }
.dotc { width: 8px; height: 8px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
.dotc.nohit { background: #e5484d; }
.dotc.low { background: #d97706; }
.dotc.norm { background: #8a90a6; }

/* 图表区 */
.chart-grid { display: grid; grid-template-columns: 1.35fr 1fr; gap: 16px; margin-bottom: 16px; }
.trend-box { width: 100%; height: 220px; }
.reason-bars { display: flex; flex-direction: column; gap: 11px; padding-top: 4px; }
.reason-row { display: grid; grid-template-columns: 118px minmax(0, 1fr) 78px; align-items: center; gap: 9px; font-size: 12.5px; }
.reason-name { color: var(--text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.reason-track { height: 9px; background: var(--line-soft); border-radius: 6px; overflow: hidden; }
.reason-fill { height: 100%; border-radius: 6px; background: linear-gradient(90deg, #f0899a, #e5484d); transition: width .35s ease; }
.reason-num { text-align: right; font-weight: 650; color: var(--text); font-variant-numeric: tabular-nums; }
.reason-num em { font-style: normal; font-weight: 400; color: var(--muted); font-size: 11px; margin-left: 3px; }
.empty-mini { color: var(--muted); font-size: 13px; text-align: center; padding: 28px 0; }

@media (max-width: 1180px) {
  .ov-grid { grid-template-columns: repeat(2, 1fr); }
  .chart-grid { grid-template-columns: 1fr; }
}
@media (max-width: 860px) {
  .reason-row { grid-template-columns: 96px minmax(0, 1fr) 72px; }
}
</style>
