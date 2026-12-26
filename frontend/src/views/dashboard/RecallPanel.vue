<template>
  <div class="recall-pane">
      <div class="card insight-card mb-card">
        <div class="card-title">
          <div>
            <h3>召回质量</h3>
            <span class="t2">按知识库分轨统计 · 未重排参考线 {{ plainSum.low_line }} · 已重排参考线 {{ rerankSum.low_line }}</span>
          </div>
          <span v-if="totalSuggest" class="quality-warn">⚠ {{ totalSuggest }} 项建议优化</span>
          <span v-else class="quality-ok">✓ 召回正常</span>
        </div>
        <div class="quality-summary two-track">
          <div class="qs-block">
            <div class="qs-title"><span class="track-dot pl"></span>未重排（融合分）<em>参考线 {{ plainSum.low_line }}</em></div>
            <div class="qs-items">
              <div><span>平均 top1</span><b :class="{ low: plainSum.avg_top && plainSum.avg_top < plainSum.low_line }">{{ plainSum.avg_top }}</b></div>
              <div><span>低分占比</span><b :class="{ low: plainSum.low_ratio > 0.3 }">{{ pct(plainSum.low_ratio) }}</b></div>
              <div><span>检索</span><b>{{ plainSum.calls }}</b></div>
            </div>
          </div>
          <div class="qs-block">
            <div class="qs-title"><span class="track-dot rr"></span>已重排（精排分）<em>参考线 {{ rerankSum.low_line }}</em></div>
            <div class="qs-items">
              <div><span>平均 top1</span><b :class="{ low: rerankSum.avg_top && rerankSum.avg_top < rerankSum.low_line }">{{ rerankSum.avg_top }}</b></div>
              <div><span>低分占比</span><b :class="{ low: rerankSum.low_ratio > 0.3 }">{{ pct(rerankSum.low_ratio) }}</b></div>
              <div><span>检索</span><b>{{ rerankSum.calls }}</b></div>
            </div>
          </div>
        </div>
        <div class="track-row">
          <div class="track-switch">
            <button :class="{ on: recallTrack === 'plain' }" @click="recallTrack = 'plain'">未重排（融合分）</button>
            <button :class="{ on: recallTrack === 'rerank' }" @click="recallTrack = 'rerank'">已重排（精排分）</button>
          </div>
          <span class="track-hint">按平均 top1 从低到高取前 5 · 样本 ≥ {{ RECALL_MIN_CALLS }} 次 · {{ recallTrack === 'rerank' ? '已重排' : '未重排' }}共 {{ recallTrackTotal }} 条<template v-if="recallLowSample">（另有 {{ recallLowSample }} 条样本不足未计入）</template></span>
        </div>
        <div v-if="recallRows.length" class="quality-table">
          <div class="qt-head"><span>知识库</span><span>top1</span><span>低分占比</span><span>检索</span></div>
          <div v-for="r in recallRows" :key="r.kb_id + '-' + (r.reranked ? 'r' : 'p')" class="qt-row" :class="{ suggest: r.suggest, track2: r.reranked }">
            <span class="qt-namewrap">
              <router-link v-if="r.can_open" :to="'/kb/' + r.kb_id" class="qt-name qt-link" :title="'查看知识库：' + r.kb_name">{{ r.kb_name }}</router-link>
              <span v-else class="qt-name qt-locked" :title="r.hint || r.kb_name">{{ r.kb_name }}<i class="lock-ico">🔒</i></span>
            </span>
            <span :class="{ low: r.avg_top < trackLine(r) }" :title="'本轨参考线 ' + trackLine(r)">{{ r.avg_top }}</span>
            <span :class="{ low: r.low_ratio > 0.3 }">{{ pct(r.low_ratio) }}</span>
            <span>{{ r.calls }}</span>
          </div>
        </div>
        <div v-else class="empty-mini">
          <template v-if="recallLowSample">该轨道仅有样本不足（检索 &lt; {{ RECALL_MIN_CALLS }} 次）的记录，暂不参与排序</template>
          <template v-else>{{ recallTrack === 'rerank' ? '已重排' : '未重排' }}轨道暂无带召回分数的检索记录</template>
        </div>
        <div class="recall-trend-wrap">
          <div class="recall-trend-head">top1 分趋势 <span class="t2">双轨各按自己的参考线（虚线）</span></div>
          <div ref="recallEl" class="chart-box recall-box"></div>
        </div>
        <div class="quality-tip">💡 未重排用融合分、已重排用归一化精排分，两条参考线互不混用；某库某轨平均 top1 持续偏低或低分占比高，可调整切块大小、检索配置或重排序接口。</div>
      </div>
    <!-- 用户反馈 -->
    <div class="card fb-card">
      <div class="card-title">
        <div><h3>用户反馈</h3><span class="t2">近 {{ data.days }} 天 · 网页反馈与 Agent 模型自动回传</span></div>
        <router-link to="/feedback" class="more">去反馈工作台 →</router-link>
      </div>
      <div class="fb-stats fb-slim">
        <div class="fb-stat">
          <span>有帮助率</span>
          <b :class="{ low: fbSum.total > 0 && fbSum.helpful_rate != null && fbSum.helpful_rate < 0.6 }">{{ pct(fbSum.helpful_rate) }}</b>
          <em>共 {{ fbSum.total || 0 }} 条反馈</em>
        </div>
        <div class="fb-stat">
          <span>好评</span>
          <b class="ok">{{ fbSum.up || 0 }}</b>
          <em>未重排 {{ pct(fbSum.by_track?.plain?.helpful_rate) }} · 已重排 {{ pct(fbSum.by_track?.rerank?.helpful_rate) }}</em>
        </div>
        <div class="fb-stat">
          <span>差评</span>
          <b class="bad">{{ fbSum.down || 0 }}</b>
          <em>{{ fbSum.down_unhandled ? fbSum.down_unhandled + ' 条待处理' : '已全部处理' }}</em>
        </div>
      </div>
      <div class="fb-links">
        <router-link to="/feedback" class="fb-link">差评原因分布与每日趋势 →</router-link>
        <router-link :to="{ path: '/feedback', query: { tab: 'work' } }" class="fb-link">差评工作台（待处理 {{ fbSum.down_unhandled || 0 }}）→</router-link>
        <router-link :to="{ path: '/feedback', query: { tab: 'tuning' } }" class="fb-link">调参建议 →</router-link>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { pct } from '../../utils/format'
import { useEchartGroup } from '../../composables/useEcharts'

const props = defineProps({
  data: { type: Object, required: true },
})

const recallEl = ref(null)
const charts = useEchartGroup()

const rs = computed(() => props.data?.recall_summary || {})
const plainSum = computed(() => rs.value.plain || {
  calls: rs.value.calls ?? 0, avg_top: rs.value.avg_top ?? 0, low_ratio: rs.value.low_ratio ?? 0,
  low_line: rs.value.low_line ?? 0.45, suggest_count: rs.value.suggest_count ?? 0,
})
const rerankSum = computed(() => rs.value.rerank || {
  calls: 0, avg_top: 0, low_ratio: 0, low_line: rs.value.rerank_low_line ?? rs.value.low_line ?? 0.45, suggest_count: 0,
})
const totalSuggest = computed(() => (plainSum.value.suggest_count || 0) + (rerankSum.value.suggest_count || 0))

// 召回质量：只看某一轨「平均 top1 最低」的前 5（低分才需要排查），按钮在「未重排 / 已重排」间切换；
// 检索次数不足 2 次的轨道分数波动大，不参与排序与展示，避免个别样例占据前排。
const RECALL_MIN_CALLS = 2
const recallTrack = ref('plain')
const recallTrackRaw = computed(() => {
  const all = props.data?.recall_quality || []
  const wantRerank = recallTrack.value === 'rerank'
  return all.filter(r => !!r.reranked === wantRerank)
})
const recallTrackAll = computed(() => recallTrackRaw.value.filter(r => (r.calls || 0) >= RECALL_MIN_CALLS))
const recallTrackTotal = computed(() => recallTrackAll.value.length)
const recallLowSample = computed(() => recallTrackRaw.value.length - recallTrackAll.value.length)
const recallRows = computed(() =>
  recallTrackAll.value.slice()
    .sort((a, b) => (Number(a.avg_top) || 0) - (Number(b.avg_top) || 0))
    .slice(0, 5)
)
function trackLine(r) {
  return r.low_line ?? (r.reranked ? rerankSum.value.low_line : plainSum.value.low_line)
}

const fbSum = computed(() => props.data?.feedback_summary || {})

function renderRecallChart() {
  const d = props.data
  if (!d || !recallEl.value) return
  const palette = { primary: '#4f46e5', primary2: '#6366f1', ok: '#12a150', text: '#5b6478', line: '#eef0f6' }
  const rt = d.recall_trend || []
  const rtLabels = rt.map(t => t.date.slice(5))
  const plainLine = plainSum.value.low_line
  const rrLine = rerankSum.value.low_line
  const hasRt = rt.some(t => t.top_score != null || t.rerank_top_score != null)
  const markLines = []
  if (hasRt && plainLine != null) {
    markLines.push({
      yAxis: plainLine,
      lineStyle: { color: '#94a3b8', type: 'dashed', width: 1 },
      label: { formatter: '未重排 {{c}}', position: 'insideStartTop', fontSize: 10, color: '#64748b' },
    })
  }
  if (hasRt && rrLine != null) {
    markLines.push({
      yAxis: rrLine,
      lineStyle: { color: '#1fa88f', type: 'dashed', width: 1 },
      label: { formatter: '已重排 {{c}}', position: 'insideEndTop', fontSize: 10, color: '#0e7a5f' },
    })
  }
  charts.mount('recall', recallEl.value, {
    grid: { left: 4, right: 10, top: 26, bottom: 2, containLabel: true },
    tooltip: {
      trigger: 'axis', confine: true,
      backgroundColor: 'rgba(255,255,255,.98)', borderColor: palette.line, borderWidth: 1,
      padding: [8, 12], textStyle: { color: '#1e2433', fontSize: 12 },
      formatter: function (ps) {
        if (!ps || !ps.length) return ''
        let html = `<div style="font-weight:600;margin-bottom:5px;color:#1e2433">${ps[0].axisValue || ''}</div>`
        ps.forEach(function (p) {
          const v = p.value == null ? '—' : Number(p.value).toFixed(3)
          html += `<div style="display:flex;align-items:center;gap:8px;margin:3px 0;color:#5b6478">` +
            `<span style="width:8px;height:8px;border-radius:50%;background:${p.color};flex-shrink:0"></span>` +
            `<span style="flex:1">${p.seriesName}</span>` +
            `<b style="color:#1e2433;margin-left:14px">${v}</b></div>`
        })
        return html
      },
    },
    legend: { data: ['未重排（融合分）', '已重排（精排分）'], top: 0, right: 0, itemWidth: 10, itemHeight: 10, textStyle: { color: palette.text, fontSize: 10 } },
    xAxis: { type: 'category', data: rtLabels, boundaryGap: false, axisLine: { lineStyle: { color: palette.line } }, axisLabel: { color: palette.text, fontSize: 10, interval: rtLabels.length > 14 ? 2 : 1 }, axisTick: { show: false } },
    yAxis: { type: 'value', min: 0, max: 1, interval: 0.25, splitLine: { lineStyle: { color: palette.line, type: 'dashed' } }, axisLabel: { color: palette.text, fontSize: 10 } },
    series: hasRt ? [
      {
        name: '未重排（融合分）', type: 'line', smooth: true, connectNulls: true, symbol: 'circle', symbolSize: 5,
        data: rt.map(t => t.top_score), lineStyle: { color: palette.primary, width: 2 }, itemStyle: { color: palette.primary },
        markLine: markLines.length ? { silent: true, symbol: 'none', data: markLines } : undefined,
      },
      {
        name: '已重排（精排分）', type: 'line', smooth: true, connectNulls: true, symbol: 'circle', symbolSize: 5,
        data: rt.map(t => t.rerank_top_score), lineStyle: { color: '#1fa88f', width: 2 }, itemStyle: { color: '#1fa88f' },
      },
    ] : [],
    graphic: hasRt ? [] : [{ type: 'text', left: 'center', top: 'middle', style: { text: '暂无召回分数趋势', fill: '#b8bfcc', fontSize: 12 } }],
  })
}

async function render() {
  await nextTick()
  renderRecallChart()
}

watch(() => props.data, render)
onMounted(render)
onBeforeUnmount(() => charts.disposeAll())
defineExpose({ resize: charts.resize })
</script>

<style scoped>
/* 卡片通用 */
.card { background: var(--card); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); padding: 18px 20px; }
.card-title { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
.card-title h3 { font-size: 15px; }
.card-title .t2 { font-size: 12px; display: block; margin-top: 1px; }
.more { font-size: 12px; color: var(--primary); font-weight: 600; }
.chart-box { width: 100%; height: 260px; }
.insight-card { min-width: 0; }
.mb-card { margin-bottom: 16px; }

.quality-warn { font-size: 11px; padding: 3px 9px; border-radius: 20px; background: var(--danger-soft); color: var(--danger); font-weight: 600; }
.quality-ok { font-size: 11px; padding: 3px 9px; border-radius: 20px; background: #e8f5ee; color: var(--ok); font-weight: 600; }
.quality-summary { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 12px; }
.quality-summary > div { background: var(--bg); border-radius: 9px; padding: 9px 11px; }
.quality-summary span { display: block; font-size: 11px; color: var(--muted); }
.quality-summary b { display: block; font-size: 18px; font-weight: 700; margin-top: 2px; }
b.low, .qt-row .low { color: var(--danger) !important; }
.quality-summary.two-track { grid-template-columns: 1fr 1fr; }
.qs-title { display: flex; align-items: center; gap: 5px; font-size: 11px; font-weight: 600; color: var(--text-2); margin-bottom: 6px; flex-wrap: wrap; }
.qs-title em { font-style: normal; font-weight: 500; color: var(--muted); margin-left: auto; font-size: 10px; }
.track-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.track-dot.pl { background: var(--primary); }
.track-dot.rr { background: #1fa88f; }
.qs-items { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
.qs-items span { display: block; font-size: 10px; color: var(--muted); }
.qs-items b { display: block; font-size: 15px; font-weight: 700; margin-top: 1px; }
.track-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 8px; flex-wrap: wrap; }
.track-switch { display: inline-flex; border: 1px solid var(--line); border-radius: 8px; overflow: hidden; background: #fff; }
.track-switch button { border: none; background: transparent; padding: 5px 12px; font-size: 12px; color: var(--muted); cursor: pointer; }
.track-switch button:hover { color: var(--text); }
.track-switch button.on { background: var(--primary-soft); color: var(--primary); font-weight: 600; }
.track-hint { font-size: 11px; color: var(--muted); }
.quality-table { font-size: 12px; }
.qt-head, .qt-row { display: grid; grid-template-columns: 1fr 60px 78px 46px; gap: 6px; align-items: center; padding: 6px 4px; }
.qt-head { color: var(--muted); font-size: 11px; border-bottom: 1px solid var(--line); }
.qt-head span:not(:first-child), .qt-row span:not(:first-child) { text-align: right; }
.qt-row { border-bottom: 1px solid var(--line-soft); }
.qt-row.suggest { background: #fff6f6; }
.qt-row.track2 { background: #f4fbf9; }
.qt-row.track2.suggest { background: #fff6f6; }
.qt-namewrap { display: flex; align-items: center; gap: 5px; min-width: 0; }
.qt-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.qt-link { color: var(--primary); font-weight: 600; }
.qt-link:hover { text-decoration: underline; }
.qt-locked { color: var(--muted); }
.lock-ico { font-style: normal; font-size: 10px; margin-left: 3px; opacity: .7; }
.recall-trend-wrap { margin-top: 12px; padding-top: 10px; border-top: 1px dashed var(--line); }
.recall-trend-head { display: flex; align-items: baseline; gap: 8px; font-size: 12px; font-weight: 600; color: var(--text-2); }
.recall-trend-head .t2 { font-size: 11px; font-weight: 400; }
.recall-box { height: 150px; }
.quality-tip { font-size: 11px; color: var(--muted); margin-top: 10px; line-height: 1.5; }
.empty-mini { color: var(--muted); font-size: 13px; text-align: center; padding: 30px 0; }

/* 用户反馈（概览只留 3 个数字 + 跳转，明细在反馈工作台） */
.fb-card { margin-bottom: 16px; }
.fb-stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 9px; margin-bottom: 10px; }
.fb-stat { background: var(--bg); border-radius: 9px; padding: 9px 11px; min-width: 0; }
.fb-stat span { display: block; font-size: 11px; color: var(--muted); }
.fb-stat b { display: block; font-size: 19px; font-weight: 700; margin-top: 2px; color: var(--text); }
.fb-stat b.ok { color: var(--ok); }
.fb-stat b.bad { color: var(--danger); }
.fb-stat b.low { color: var(--danger); }
.fb-stat em { display: block; font-style: normal; font-size: 10.5px; color: var(--muted); margin-top: 2px; line-height: 1.4; }
.fb-links { display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 12.5px; }
.fb-link { color: var(--primary); text-decoration: none; }
.fb-link:hover { text-decoration: underline; }

.t2 { color: var(--muted); }

@media (max-width: 1180px) {
  .fb-stats { grid-template-columns: repeat(2, 1fr); }
}
@media (max-width: 640px) {
  .quality-summary { grid-template-columns: 1fr; }
}
</style>
