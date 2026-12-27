<template>
  <div class="fb-page">
    <div class="page-head">
      <h1><span class="ic-badge"><MessageSquareWarning :size="18" /></span> 反馈与调优</h1>
      <p>把差评收口成待处理清单（网页反馈与 Agent 模型自动回传都在这里），并基于反馈与检索质量给出可一键应用的调参建议。</p>
    </div>

    <!-- 空间 / 时间窗口 -->
    <div class="card ctrl-bar">
      <span class="ctrl-l">空间
        <ScopeSwitch compact />
      </span>
      <div class="dayswitch">
        <button v-for="d in [7, 14, 30, 90]" :key="d" :class="{ on: days === d }" @click="setDays(d)">{{ d }}天</button>
      </div>
      <button class="ghost small" :disabled="loading" @click="reloadAll">⟳ 刷新</button>
      <span class="spacer"></span>
      <span class="hint win-hint">{{ summary?.scope_label || '' }} · 统计窗口近 {{ summary?.days || days }} 天</span>
    </div>

    <!-- 主区：Tab（概览 / 差评工作台 / 调参建议） -->
    <div class="card main-card">
      <div class="fb-tabs">
        <button class="tab-btn" :class="{ on: tab === 'overview' }" @click="switchTab('overview')">概览</button>
        <button class="tab-btn" :class="{ on: tab === 'work' }" @click="switchTab('work')">
          差评工作台
          <em v-if="summary?.down_unhandled" class="tab-badge">{{ summary.down_unhandled }}</em>
        </button>
        <button class="tab-btn" :class="{ on: tab === 'tuning' }" @click="switchTab('tuning')">
          调参建议
          <em v-if="tuningActionable" class="tab-badge warn">{{ tuningActionable }}</em>
        </button>
        <span class="spacer"></span>
        <span v-if="tab === 'overview'" class="hint" style="margin:0">有帮助率 · 每日趋势 · 差评原因分布</span>
        <span v-else-if="tab === 'work'" class="hint" style="margin:0">未处理优先排列 · 支持网页反馈与 Agent 模型自动回传（MCP / REST）</span>
      </div>

      <!-- 概览 -->
      <OverviewPanel v-if="tab === 'overview'" />
      <!-- 差评工作台 -->
      <WorkbenchPanel v-else-if="tab === 'work'" />
      <!-- 调参建议 -->
      <TuningPanel v-else />
    </div>

    <FeedbackDetailModal />
    <ConvertModal />
    <ReclassifyModal />
  </div>
</template>

<script setup>
import { watch, onActivated, provide } from 'vue'
import { useRoute } from 'vue-router'
import { MessageSquareWarning } from 'lucide-vue-next'
import ScopeSwitch from '../components/layout/ScopeSwitch.vue'
import { scopeState, loadScopes } from '../composables/useScope'
import { FEEDBACK_KEY } from './feedback/context'
import { useFeedbackCore } from './feedback/useFeedbackCore'
import { useFeedbackWorkbench } from './feedback/useFeedbackWorkbench'
import { useFeedbackTuning } from './feedback/useFeedbackTuning'
import OverviewPanel from './feedback/OverviewPanel.vue'
import WorkbenchPanel from './feedback/WorkbenchPanel.vue'
import TuningPanel from './feedback/TuningPanel.vue'
import FeedbackDetailModal from './feedback/FeedbackDetailModal.vue'
import ConvertModal from './feedback/ConvertModal.vue'
import ReclassifyModal from './feedback/ReclassifyModal.vue'

const route = useRoute()
const core = useFeedbackCore()
const wb = useFeedbackWorkbench(core)
const tuning = useFeedbackTuning(core)
provide(FEEDBACK_KEY, { ...core, ...wb, ...tuning })

const { loading, days, summary, tab } = core
const { tuningActionable } = tuning

// 支持从概览 / 其他页直达某个 Tab：/feedback?tab=work、?tab=tuning
function tabFromQuery() {
  const t = String(route.query.tab || '')
  return ['overview', 'work', 'tuning'].includes(t) ? t : ''
}

function setDays(d) {
  if (days.value === d) return
  days.value = d
  reloadAll()
}

async function reloadAll() {
  loading.value = true
  try {
    await core.loadSummary()
    await Promise.all([wb.loadList(1), tuning.loadTuningOverview().catch(() => null)])
    if (tab.value === 'tuning') await tuning.loadTuning()
  } catch { /* api 已弹提示 */ }
  finally { loading.value = false }
}

async function switchTab(t) {
  tab.value = t
  if (t === 'tuning' && !tuning.detailLoaded.value) {
    try { await tuning.loadTuning() } catch { /* api 已弹提示 */ }
  }
}

// 全局空间切换：已加载过后立即按新空间重取
watch(() => scopeState.scope, (s) => {
  if (s && summary.value) reloadAll()
})

onActivated(async () => {
  if (!scopeState.ready) await loadScopes()
  const wantTab = tabFromQuery()
  if (wantTab && wantTab !== tab.value) {
    tab.value = wantTab
    tuning.detailLoaded.value = false   // 允许从链接直接落进调参建议 Tab 时加载详情
  }
  await Promise.all([core.loadKbs(), core.loadReasons()])
  await reloadAll()
})
</script>

<style scoped>
.fb-page { width: 100%; }

/* 控制条 */
.ctrl-bar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding: 12px 16px; margin-bottom: 16px; }
.ctrl-l { display: inline-flex; align-items: center; gap: 8px; font-size: 13px; color: var(--text-2); }
.dayswitch { display: flex; background: #fff; border: 1px solid var(--line); border-radius: 9px; padding: 3px; }
.dayswitch button { border: none; background: transparent; padding: 5px 11px; font-size: 12px; color: var(--muted); border-radius: 6px; }
.dayswitch button:hover { background: var(--line-soft); color: var(--text); }
.dayswitch button.on { background: var(--primary-soft); color: var(--primary); font-weight: 600; }
.win-hint { margin: 0; white-space: nowrap; }

/* Tab */
.main-card { padding-top: 0; }
.fb-tabs { display: flex; align-items: center; gap: 4px; border-bottom: 1px solid var(--line); margin: 0 -4px 14px; padding: 4px 4px 0; flex-wrap: wrap; }
.tab-btn { border: none; background: transparent; padding: 11px 14px; font-size: 14px; font-weight: 600; color: var(--muted); border-bottom: 2px solid transparent; margin-bottom: -1px; border-radius: 0; display: inline-flex; align-items: center; gap: 6px; }
.tab-btn:hover { color: var(--text); background: transparent; transform: none; }
.tab-btn.on { color: var(--primary); border-bottom-color: var(--primary); }
.tab-badge { font-style: normal; font-size: 11px; font-weight: 700; background: var(--danger-soft); color: var(--danger); padding: 1px 7px; border-radius: 10px; }
.tab-badge.warn { background: var(--warn-soft); color: var(--warn); }
.fb-tabs .hint { font-size: 11.5px; }
</style>
