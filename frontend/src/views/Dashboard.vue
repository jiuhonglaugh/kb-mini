<template>
  <div class="dash-page">
    <div class="dash-head">
      <div>
        <h1 class="dash-title"><LayoutDashboard :size="22" /> 概览</h1>
        <p class="t2">{{ greeting }}，{{ authState.user?.username }} · {{ todayText }} · 当前空间：<b>{{ scopeLabel }}</b></p>
      </div>
      <div class="head-actions">
        <ScopeSwitch />
        <div v-if="tab !== 'ops'" class="dayswitch">
          <button v-for="d in [7, 14, 30]" :key="d" :class="{ on: days === d }" @click="setDays(d)">{{ d }}天</button>
        </div>
        <button class="ghost" @click="refreshCurrent" :disabled="loading || refreshing">
          <span class="ico" :class="{ spin: loading || refreshing }">⟳</span> 刷新
        </button>
        <router-link to="/kbs" class="primary btn-link">＋ 新建知识库</router-link>
      </div>
    </div>

    <div class="dash-tabs">
      <button v-for="t in tabs" :key="t.key" class="dash-tab" :class="{ on: tab === t.key }" @click="setTab(t.key)">{{ t.label }}</button>
    </div>

    <div v-if="loading && !data" class="loading-state"><div class="spinner"></div> 正在加载概览数据…</div>

    <template v-else-if="data">
      <!-- 总览 -->
      <div v-show="tab === 'overview'" class="tab-pane">
        <OverviewPanel ref="overviewRef" :data="data" />
      </div>

      <!-- 召回与质量 -->
      <div v-show="tab === 'recall'" class="tab-pane">
        <RecallPanel ref="recallRef" :data="data" />
      </div>

      <!-- 服务与任务（仅管理员可见系统级信息，其余按当前空间与知识库权限隔离） -->
      <div v-if="tab === 'ops'" class="tab-pane">
        <OpsPanel
          ref="opsRef"
          :data="data"
          :health-at="healthAt"
          :refreshing="refreshing"
          :emb-desc="embDesc"
          :qa-desc="qaDesc"
          @refresh-health="refreshHealth"
        />
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onActivated, onBeforeUnmount, nextTick } from 'vue'
import { LayoutDashboard } from 'lucide-vue-next'
import { useRoute, useRouter } from 'vue-router'
import { get, toast } from '../api'
import { authState } from '../store'
import { scopeState, scopeLabel, loadScopes } from '../composables/useScope'
import ScopeSwitch from '../components/layout/ScopeSwitch.vue'
import OverviewPanel from './dashboard/OverviewPanel.vue'
import RecallPanel from './dashboard/RecallPanel.vue'
import OpsPanel from './dashboard/OpsPanel.vue'

const data = ref(null)
const loading = ref(false)
const days = ref(14)
const overviewRef = ref(null)
const recallRef = ref(null)
const opsRef = ref(null)

// ---- 页内子菜单：总览 / 召回与质量 / 服务与任务 ----
const route = useRoute()
const router = useRouter()
const tabs = [
  { key: 'overview', label: '总览' },
  { key: 'recall', label: '召回与质量' },
  { key: 'ops', label: '服务与任务' },
]
const tab = ref('overview')
function tabFromQuery() {
  const t = String(route.query.tab || '')
  if (t === 'ops' || t === 'recall') return t
  return ''
}
function setTab(name) {
  if (tab.value === name) return
  tab.value = name
  router.replace({ query: { ...route.query, tab: name === 'overview' ? undefined : name } })
  // 服务与任务页的数据由 OpsPanel 自己持有：切入时（v-if 重新挂载后）触发一次加载
  if (name === 'ops') nextTick(() => { opsRef.value?.load() })
  nextTick(() => { requestAnimationFrame(() => onResize()) })
}

const greeting = computed(() => {
  const h = new Date().getHours()
  if (h < 6) return '夜深了'
  if (h < 11) return '早上好'
  if (h < 14) return '中午好'
  if (h < 18) return '下午好'
  return '晚上好'
})
const todayText = computed(() => new Date().toLocaleDateString('zh-CN', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' }))

// 系统状态卡片里的默认接口描述（透传给 OpsPanel）
const embDesc = computed(() => {
  const h = data.value?.health
  if (!h) return '—'
  const name = h.embedding_name || '默认接口'
  const model = h.embedding_model
  const detail = model ? (h.embedding_dim ? `${model} · ${h.embedding_dim}维` : model) : (h.embedding_ok ? '自动探测' : '待探测')
  return `${h.embedding_ok ? '' : '未探测 · '}${name}（${detail}）`
})
const qaDesc = computed(() => {
  const h = data.value?.health
  if (!h) return '—'
  const name = h.qa_name || '默认接口'
  const model = h.qa_model
  return `${h.qa_enabled ? '' : '未启用 · '}${name}${model ? '（' + model + '）' : ''}`
})

function setDays(d) {
  if (days.value === d) return
  days.value = d
  load()
}

const refreshing = ref(false)
const healthAt = ref('')
function clockText() {
  const d = new Date()
  return [d.getHours(), d.getMinutes(), d.getSeconds()].map(n => String(n).padStart(2, '0')).join(':')
}

async function load() {
  loading.value = true
  try {
    data.value = await get('/api/dashboard', { params: { days: days.value, scope: scopeState.scope } })
    healthAt.value = clockText()
  } finally {
    loading.value = false
  }
}

// 系统状态「刷新状态」：重新拉取最新接口状态 / 索引状态 / 统计（在服务与任务页时连同调度器与存储一起刷新），成功后提示
async function refreshHealth() {
  if (refreshing.value) return
  refreshing.value = true
  try {
    await load()
    if (tab.value === 'ops') await opsRef.value?.load()
    toast('系统状态已更新', 'success')
  } catch { /* 失败原因已由 api 层统一提示 */ } finally {
    refreshing.value = false
  }
}

// 顶部「刷新」：按当前 Tab 刷新（总览 / 召回 → 概览数据；服务与任务 → 概览数据 + 调度器与存储）
async function refreshCurrent() {
  if (refreshing.value || loading.value) return
  if (tab.value === 'ops') {
    refreshing.value = true
    try {
      await Promise.all([load(), opsRef.value?.load()])
      toast('服务与任务状态已更新', 'success')
    } catch { /* 失败原因已由 api 层统一提示 */ } finally {
      refreshing.value = false
    }
    return
  }
  await refreshHealth()
}

function onResize() {
  overviewRef.value?.resize()
  recallRef.value?.resize()
  opsRef.value?.resize()
}

// 全局空间切换：数据已加载时立即按新空间重取（未加载时由 onActivated 首取）；
// 服务与任务带空间维度，由 OpsPanel 自己监听空间切换重取（数据隔离：只统计当前空间与权限内的知识库）
watch(() => scopeState.scope, (s) => {
  if (!s) return
  if (data.value) load()
})

onMounted(() => {
  window.addEventListener('resize', onResize)
})
// keep-alive 缓存：首次进入与每次切回都刷新数据（统计会随时间变化），
// 并在 DOM 稳定后重算图表尺寸，否则 ECharts 仍按离开时的尺寸绘制，表现为空白/塌陷。
onActivated(async () => {
  if (!scopeState.ready) await loadScopes()
  // URL ?tab= 决定进入哪个子页（无参数回到总览）
  const want = tabFromQuery() || 'overview'
  if (want !== tab.value) tab.value = want
  await load()
  if (tab.value === 'ops') {
    await nextTick()
    opsRef.value?.load()
  }
  nextTick(() => { requestAnimationFrame(() => onResize()) })
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
})
</script>

<style scoped>
.dash-page { width: 100%; }
.dash-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; margin-bottom: 22px; }
.dash-head h1 { font-size: 26px; }
.dash-head .t2 { margin-top: 3px; }
.head-actions { display: flex; align-items: center; gap: 10px; }
.dayswitch { display: flex; background: #fff; border: 1px solid var(--line); border-radius: 9px; padding: 3px; }
.dayswitch button { border: none; background: transparent; padding: 5px 11px; font-size: 12px; color: var(--muted); border-radius: 6px; }
.dayswitch button:hover { background: var(--line-soft); color: var(--text); }
.dayswitch button.on { background: var(--primary-soft); color: var(--primary); font-weight: 600; }
.head-actions .ico { font-size: 15px; }
.btn-link { padding: 9px 17px; border-radius: 9px; font-size: 14px; font-weight: 500; background: linear-gradient(135deg, var(--primary), var(--primary-2)); color: #fff; box-shadow: 0 4px 12px rgba(79,70,229,.25); transition: all .18s; white-space: nowrap; }
.btn-link:hover { background: linear-gradient(135deg, #4338ca, #5457ec); box-shadow: 0 6px 18px rgba(79,70,229,.38); color: #fff; transform: translateY(-1px); }

.loading-state { display: flex; align-items: center; gap: 10px; color: var(--muted); padding: 60px 0; justify-content: center; }
.spinner { width: 18px; height: 18px; border: 2px solid var(--line); border-top-color: var(--primary); border-radius: 50%; animation: spin .7s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

.t2 { color: var(--muted); }

.dash-page > .dash-head { margin-bottom: 20px; }
.dash-title { display: flex; align-items: center; gap: 9px; font-size: 23px; font-weight: 750; letter-spacing: -.3px; }
.dash-title svg { color: var(--primary); }
.dash-head p { margin-top: 6px; }

/* ---- 页内子菜单 ---- */
.dash-tabs { display: flex; gap: 6px; margin-bottom: 18px; border-bottom: 1px solid var(--line); padding-bottom: 0; }
.dash-tab { border: none; background: transparent; padding: 9px 16px; font-size: 14px; color: var(--text-2); cursor: pointer; border-bottom: 2px solid transparent; margin-bottom: -1px; border-radius: 8px 8px 0 0; transition: color .15s, background .15s; }
.dash-tab:hover { color: var(--text); background: var(--line-soft); }
.dash-tab.on { color: var(--primary); font-weight: 600; border-bottom-color: var(--primary); }
.tab-pane { min-width: 0; }
.head-actions .spin { display: inline-block; animation: spin .8s linear infinite; }

@media (max-width: 640px) {
  .dash-head { flex-direction: column; align-items: flex-start; gap: 14px; }
  .dash-title { font-size: 20px; }
  .head-actions { flex-wrap: wrap; width: 100%; }
}
</style>
