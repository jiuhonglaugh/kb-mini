<template>
  <div class="overview-pane">
    <!-- 统计卡片 -->
    <div class="stat-grid">
      <div class="stat-card">
        <div class="stat-ic c1">▤</div>
        <div class="stat-body"><div class="stat-num">{{ data.overview.kb_count }}</div><div class="stat-label">知识库</div></div>
      </div>
      <div class="stat-card">
        <div class="stat-ic c2">📄</div>
        <div class="stat-body"><div class="stat-num">{{ data.overview.doc_count }}</div><div class="stat-label">文档</div></div>
      </div>
      <div class="stat-card">
        <div class="stat-ic c3">🧩</div>
        <div class="stat-body"><div class="stat-num">{{ fmt(data.overview.chunk_count) }}</div><div class="stat-label">切块</div></div>
      </div>
      <div class="stat-card">
        <div class="stat-ic c4">💬</div>
        <div class="stat-body"><div class="stat-num">{{ fmt(data.overview.qa_count) }}</div><div class="stat-label">问答 <em>今日 +{{ data.overview.qa_today }}</em></div></div>
      </div>
      <div class="stat-card">
        <div class="stat-ic c5">⌕</div>
        <div class="stat-body"><div class="stat-num">{{ fmt(data.overview.test_count) }}</div><div class="stat-label">检索 <em>今日 +{{ data.overview.retrieve_today }}</em></div></div>
      </div>
      <div class="stat-card">
        <div class="stat-ic c6">⚿</div>
        <div class="stat-body"><div class="stat-num">{{ data.overview.token_count }}</div><div class="stat-label">有效 Token</div></div>
      </div>
    </div>

    <!-- 待重建提醒 -->
    <div v-if="data.needs_reindex.length" class="alert-card">
      <span class="alert-ico">⚠</span>
      <div>
        <b>{{ data.needs_reindex.length }} 个知识库需要重建索引</b>
        <div class="t2">{{ data.needs_reindex.join('、') }} 的向量化接口已变更，重建后检索才准确。</div>
      </div>
      <router-link to="/kbs" class="alert-link">前往处理 →</router-link>
    </div>

    <!-- 图表区 -->
    <div class="chart-row">
      <div class="card chart-card">
        <div class="card-title">
          <div><h3>使用趋势</h3><span class="t2">近 {{ data.days }} 天问答与检索次数</span></div>
          <div class="legend"><span class="lg qa"></span>问答 <span class="lg rt"></span>检索</div>
        </div>
        <div ref="trendEl" class="chart-box trend-box"></div>
      </div>
      <div class="card chart-card">
        <div class="card-title">
          <div><h3>知识库分布</h3><span class="t2">各库切块占比</span></div>
        </div>
        <div ref="distEl" class="chart-box dist-box"></div>
      </div>
    </div>

      <div class="insight-row single">
      <div class="card insight-card">
        <div class="card-title">
          <div><h3>调用来源</h3><span class="t2">近 {{ data.days }} 天内外部 vs 内部调用</span></div>
          <span class="ext-badge" :class="{ on: data.channel_dist.external > 0 }">外部 {{ data.channel_dist.external }}</span>
        </div>
        <div class="channel-bars">
          <div class="chbar-item">
            <div class="chbar-top"><span><i class="dotc web"></i>网页 WEB</span><b>{{ data.channel_dist.web }}</b></div>
            <div class="chbar-track"><div class="chbar-fill web" :style="{ width: chPct(data.channel_dist.web) }"></div></div>
          </div>
          <div class="chbar-item">
            <div class="chbar-top"><span><i class="dotc mcp"></i>MCP 工具</span><b>{{ data.channel_dist.mcp }}</b></div>
            <div class="chbar-track"><div class="chbar-fill mcp" :style="{ width: chPct(data.channel_dist.mcp) }"></div></div>
          </div>
          <div class="chbar-item">
            <div class="chbar-top"><span><i class="dotc rest"></i>REST Token</span><b>{{ data.channel_dist.rest }}</b></div>
            <div class="chbar-track"><div class="chbar-fill rest" :style="{ width: chPct(data.channel_dist.rest) }"></div></div>
          </div>
        </div>
        <div ref="extEl" class="chart-box ext-box"></div>
      </div>
      </div>
  </div>
</template>

<script setup>
import { ref, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { int as fmt } from '../../utils/format'
import { echarts, useEchartGroup } from '../../composables/useEcharts'

const props = defineProps({
  data: { type: Object, required: true },
})

const trendEl = ref(null)
const distEl = ref(null)
const extEl = ref(null)
const charts = useEchartGroup()

const chPct = n => {
  const d = props.data?.channel_dist
  const total = (d?.web || 0) + (d?.mcp || 0) + (d?.rest || 0)
  return (total ? Math.round((n / total) * 100) : 0) + '%'
}

function renderCharts() {
  const d = props.data
  if (!d) return
  const palette = { primary: '#4f46e5', primary2: '#6366f1', ok: '#12a150', text: '#5b6478', line: '#eef0f6' }
  const labels = d.trend.map(t => t.date.slice(5))

  if (!trendEl.value) return
  charts.mount('trend', trendEl.value, {
    grid: { left: 8, right: 12, top: 24, bottom: 4, containLabel: true },
    tooltip: {
      trigger: 'axis', confine: true,
      backgroundColor: 'rgba(255,255,255,.98)', borderColor: palette.line, borderWidth: 1,
      padding: [10, 14], extraCssText: 'box-shadow:0 8px 24px rgba(20,30,60,.16);border-radius:10px;',
      textStyle: { color: '#1e2433', fontSize: 13 },
      axisPointer: { type: 'line', lineStyle: { color: '#c7cbd8', type: 'dashed' } },
      formatter: function (params) {
        if (!params || !params.length) return ''
        let html = `<div style="font-weight:600;margin-bottom:7px;color:#1e2433">${params[0].axisValue || ''}</div>`
        params.forEach(function (p) {
          const v = (p.value == null ? 0 : p.value)
          html += `<div style="display:flex;align-items:center;gap:8px;margin:4px 0;color:#5b6478">` +
            `<span style="width:9px;height:9px;border-radius:50%;background:${p.color};flex-shrink:0"></span>` +
            `<span style="flex:1">${p.seriesName}</span>` +
            `<b style="color:#1e2433;margin-left:16px;font-size:14px">${v}</b></div>`
        })
        return html
      },
    },
    legend: { show: false },
    xAxis: { type: 'category', data: labels, boundaryGap: false, axisLine: { lineStyle: { color: palette.line } }, axisLabel: { color: palette.text, fontSize: 11, interval: labels.length > 14 ? 2 : 1 }, axisTick: { show: false } },
    yAxis: { type: 'value', minInterval: 1, splitLine: { lineStyle: { color: palette.line, type: 'dashed' } }, axisLabel: { color: palette.text, fontSize: 11 } },
    series: [
      {
        name: '问答', type: 'line', smooth: true, symbol: 'circle', symbolSize: 7,
        data: d.trend.map(t => t.qa),
        label: {
          show: true, position: 'top', fontSize: 11, fontWeight: 600, color: palette.primary, distance: 8,
          formatter: function (p) { return p.value > 0 ? p.value : '' },
        },
        emphasis: { focus: 'series', scale: 1.4 },
        lineStyle: { color: palette.primary, width: 2.5 },
        itemStyle: { color: palette.primary },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: 'rgba(79,70,229,.28)' }, { offset: 1, color: 'rgba(79,70,229,.02)' },
        ]) },
      },
      {
        name: '检索', type: 'line', smooth: true, symbol: 'circle', symbolSize: 7,
        data: d.trend.map(t => t.retrieve),
        label: {
          show: true, position: 'top', fontSize: 11, fontWeight: 600, color: palette.ok, distance: 8,
          formatter: function (p) { return p.value > 0 ? p.value : '' },
        },
        emphasis: { focus: 'series', scale: 1.4 },
        lineStyle: { color: palette.ok, width: 2.5 },
        itemStyle: { color: palette.ok },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: 'rgba(18,161,80,.2)' }, { offset: 1, color: 'rgba(18,161,80,.02)' },
        ]) },
      },
    ],
  })

  const dist = d.kb_distribution
  const colors = ['#4f46e5', '#6366f1', '#12a150', '#d97706', '#0891b2', '#9333ea', '#e11d48']
  if (distEl.value) {
    if (dist.length) {
      charts.mount('dist', distEl.value, {
        tooltip: { trigger: 'item', formatter: '{b}: {c} 切块 ({d}%)', backgroundColor: '#fff', borderColor: palette.line, textStyle: { color: '#1e2433' } },
        legend: { orient: 'vertical', right: 4, top: 'middle', itemWidth: 10, itemHeight: 10, textStyle: { color: palette.text, fontSize: 11 }, formatter: name => name.length > 8 ? name.slice(0, 8) + '…' : name },
        color: colors,
        series: [{
          type: 'pie', radius: ['48%', '72%'], center: ['36%', '52%'], avoidLabelOverlap: true,
          itemStyle: { borderColor: '#fff', borderWidth: 2, borderRadius: 4 },
          label: { show: false }, labelLine: { show: false },
          data: dist.map((it, i) => ({ name: it.name, value: it.chunks, itemStyle: { color: colors[i % colors.length] } })),
        }],
        graphic: [{
          type: 'text', left: '30%', top: '45%',
          style: { text: String(fmt(d.overview.chunk_count)), fill: '#1e2433', fontSize: 22, fontWeight: 700, textAlign: 'center' },
        }, {
          type: 'text', left: '32%', top: '58%',
          style: { text: '总切块', fill: '#98a1b3', fontSize: 11, textAlign: 'center' },
        }],
      })
    } else {
      charts.mount('dist', distEl.value, {
        graphic: [{ type: 'text', left: 'center', top: 'middle', style: { text: '暂无知识库数据', fill: '#98a1b3', fontSize: 13 } }],
      })
    }
  }

  // 外部调用趋势：MCP + REST 堆叠柱状
  if (!extEl.value) return
  const ext = d.external_trend || []
  const hasExt = ext.some(t => t.mcp > 0 || t.rest > 0)
  charts.mount('ext', extEl.value, {
    grid: { left: 4, right: 8, top: 20, bottom: 2, containLabel: true },
    tooltip: {
      trigger: 'axis', confine: true,
      backgroundColor: 'rgba(255,255,255,.98)', borderColor: palette.line, borderWidth: 1,
      padding: [10, 14], extraCssText: 'box-shadow:0 8px 24px rgba(20,30,60,.16);border-radius:10px;',
      textStyle: { color: '#1e2433', fontSize: 13 },
      axisPointer: { type: 'shadow' },
      formatter: function (params) {
        if (!params || !params.length) return ''
        let html = `<div style="font-weight:600;margin-bottom:7px;color:#1e2433">${params[0].axisValue || ''}</div>`
        params.forEach(function (p) {
          const v = (p.value == null ? 0 : p.value)
          if (!v) return
          html += `<div style="display:flex;align-items:center;gap:8px;margin:4px 0;color:#5b6478">` +
            `<span style="width:9px;height:9px;border-radius:50%;background:${p.color};flex-shrink:0"></span>` +
            `<span style="flex:1">${p.seriesName}</span>` +
            `<b style="color:#1e2433;margin-left:16px;font-size:14px">${v}</b></div>`
        })
        return html || `<div style="color:#5b6478">无数据</div>`
      },
    },
    legend: { data: ['MCP', 'REST'], top: 0, right: 0, itemWidth: 10, itemHeight: 10, textStyle: { color: palette.text, fontSize: 11 } },
    xAxis: { type: 'category', data: ext.map(t => t.date.slice(5)), axisLine: { lineStyle: { color: palette.line } }, axisLabel: { color: palette.text, fontSize: 10, interval: ext.length > 14 ? 2 : 1 }, axisTick: { show: false } },
    yAxis: { type: 'value', minInterval: 1, splitLine: { lineStyle: { color: palette.line, type: 'dashed' } }, axisLabel: { color: palette.text, fontSize: 10 } },
    series: hasExt ? [
      { name: 'MCP', type: 'bar', stack: 'ext', data: ext.map(t => t.mcp), itemStyle: { color: '#d97706', borderRadius: [0, 0, 2, 2] }, barMaxWidth: 18 },
      { name: 'REST', type: 'bar', stack: 'ext', data: ext.map(t => t.rest), itemStyle: { color: '#0891b2', borderRadius: [2, 2, 0, 0] }, barMaxWidth: 18 },
    ] : [],
    graphic: hasExt ? [] : [{ type: 'text', left: 'center', top: 'middle', style: { text: '近 ' + (d.days) + ' 天暂无外部调用', fill: '#b8bfcc', fontSize: 12 } }],
  })
}

async function render() {
  await nextTick()
  renderCharts()
}

watch(() => props.data, render)
onMounted(render)
onBeforeUnmount(() => charts.disposeAll())
defineExpose({ resize: charts.resize })
</script>

<style scoped>
/* 统计卡片 */
.stat-grid { display: grid; grid-template-columns: repeat(6, 1fr); gap: 14px; margin-bottom: 16px; }
.stat-card { background: var(--card); border: 1px solid var(--line); border-radius: var(--radius); padding: 18px; display: flex; align-items: center; gap: 14px; box-shadow: var(--shadow); transition: transform .18s, box-shadow .18s; }
.stat-card:hover { transform: translateY(-2px); box-shadow: 0 10px 26px rgba(20,30,60,.1); }
.stat-ic { width: 46px; height: 46px; border-radius: 12px; display: flex; align-items: center; justify-content: center; font-size: 21px; flex-shrink: 0; }
.stat-ic.c1 { background: #eef2ff; color: #4f46e5; }
.stat-ic.c2 { background: #e8f5ee; color: #12a150; }
.stat-ic.c3 { background: #fef3e2; color: #d97706; }
.stat-ic.c4 { background: #f3eafc; color: #9333ea; }
.stat-ic.c5 { background: #e6f6fa; color: #0891b2; }
.stat-ic.c6 { background: #fdeef0; color: #e11d48; }
.stat-num { font-size: 26px; font-weight: 700; line-height: 1.1; color: var(--text); }
.stat-label { font-size: 12px; color: var(--muted); margin-top: 3px; }
.stat-label em { font-style: normal; color: var(--ok); font-size: 11px; margin-left: 3px; }

/* 提醒 */
.alert-card { display: flex; align-items: center; gap: 14px; background: #fffbe9; border: 1px solid #fde3a7; border-radius: 12px; padding: 12px 16px; margin-bottom: 16px; }
.alert-ico { font-size: 20px; color: var(--warn); }
.alert-card b { font-size: 13px; color: #92610a; }
.alert-card .t2 { font-size: 12px; color: #a67c2e; }
.alert-link { margin-left: auto; color: var(--warn); font-weight: 600; font-size: 13px; white-space: nowrap; }

/* 卡片通用 */
.card { background: var(--card); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); padding: 18px 20px; }
.card-title { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
.card-title h3 { font-size: 15px; }
.card-title .t2 { font-size: 12px; display: block; margin-top: 1px; }

/* 图表 */
.chart-row { display: grid; grid-template-columns: 1.6fr 1fr; gap: 16px; margin-bottom: 16px; }
.chart-card { min-width: 0; }
.legend { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text-2); }
.lg { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }
.lg.qa { background: var(--primary); }
.lg.rt { background: var(--ok); margin-left: 8px; }
.chart-box { width: 100%; height: 260px; }

/* 外部调用 + 调用来源 */
.insight-row { display: grid; grid-template-columns: 1fr 1.25fr; gap: 16px; margin-bottom: 16px; }
.insight-card { min-width: 0; }
.ext-badge { font-size: 11px; padding: 3px 9px; border-radius: 20px; background: var(--line-soft); color: var(--muted); font-weight: 600; }
.ext-badge.on { background: #fef3e2; color: var(--warn); }
.channel-bars { display: flex; flex-direction: column; gap: 10px; margin-bottom: 12px; }
.chbar-top { display: flex; justify-content: space-between; font-size: 12px; color: var(--text-2); margin-bottom: 5px; }
.chbar-top span { display: flex; align-items: center; gap: 6px; }
.chbar-top b { font-weight: 700; color: var(--text); }
.dotc { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.dotc.web { background: var(--primary); }
.dotc.mcp { background: #d97706; }
.dotc.rest { background: #0891b2; }
.chbar-track { height: 7px; background: var(--line-soft); border-radius: 6px; overflow: hidden; }
.chbar-fill { height: 100%; border-radius: 6px; transition: width .4s ease; }
.chbar-fill.web { background: var(--primary); }
.chbar-fill.mcp { background: #d97706; }
.chbar-fill.rest { background: #0891b2; }
.ext-box { height: 150px; }
.insight-row.single { grid-template-columns: 1fr; }
.insight-row.single .ext-box { height: 190px; }

.t2 { color: var(--muted); }

@media (max-width: 1180px) {
  .stat-grid { grid-template-columns: repeat(3, 1fr); }
  .chart-row, .insight-row { grid-template-columns: 1fr; }
}
@media (max-width: 640px) {
  .stat-grid { grid-template-columns: repeat(2, 1fr); gap: 10px; }
  .stat-card { padding: 13px; gap: 10px; }
  .stat-ic { width: 38px; height: 38px; font-size: 18px; }
  .stat-num { font-size: 21px; }
  .chart-box { height: 220px; }
}
</style>
