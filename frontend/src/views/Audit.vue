<template>
  <div>
    <div class="page-head">
      <h1><ShieldCheck :size="23" class="head-ic" /> 审计日志</h1>
      <p>查看关键操作与访问记录；默认仅显示本人记录，管理员可查看全部，父用户可按用户筛选自己创建的子用户。</p>
    </div>

    <div class="card filter-card">
      <div class="filter-grid">
        <div class="field">
          <label>空间范围</label>
          <ScopeSwitch compact />
        </div>
        <div class="field" v-if="showUserFilter">
          <label>用户</label>
          <select v-model="filters.user_id">
            <option value="">{{ isAdmin ? '全部用户' : '默认（本人）' }}</option>
            <option v-for="u in users" :key="u.id" :value="u.id">{{ u.username }}{{ u.is_self ? '（我）' : '' }}</option>
          </select>
        </div>
        <div class="field">
          <label>渠道</label>
          <select v-model="filters.channel">
            <option value="">全部渠道</option>
            <option value="web">网页 / REST</option>
            <option value="mcp">MCP</option>
          </select>
        </div>
        <div class="field">
          <label>是否重排</label>
          <select v-model="filters.rerank">
            <option value="">全部</option>
            <option value="1">已重排</option>
            <option value="0">未重排</option>
          </select>
        </div>
        <div class="field">
          <label>问题改写</label>
          <select v-model="filters.rewrite">
            <option value="">全部</option>
            <option value="0">未改写</option>
            <option value="1">兜底改写</option>
            <option value="2">总是改写</option>
          </select>
        </div>
        <div class="field">
          <label>动作</label>
          <input v-model="filters.action" placeholder="如 retrieve" @keyup.enter="apply" />
        </div>
        <div class="field">
          <label>结果</label>
          <select v-model="filters.status">
            <option value="">全部结果</option>
            <option value="success">成功</option>
            <option value="denied">已拒绝</option>
          </select>
        </div>
        <div class="field">
          <label>知识库名</label>
          <input v-model="filters.kb_name" placeholder="按库名筛选" @keyup.enter="apply" />
        </div>
        <div class="field">
          <label>文档名</label>
          <input v-model="filters.doc_name" placeholder="按文档筛选" @keyup.enter="apply" />
        </div>
        <div class="field">
          <label>关键字</label>
          <input v-model="filters.keyword" placeholder="详情 / IP / 名称" @keyup.enter="apply" />
        </div>
        <div class="field field-range">
          <label>时间范围</label>
          <DateRangePicker v-model="dateRange" />
        </div>
      </div>
      <div class="filter-actions">
        <button class="primary" @click="apply"><Search :size="15" /> 查询</button>
        <button class="ghost" @click="reset"><RotateCcw :size="15" /> 重置</button>
        <span class="count-tag">共 <b>{{ total }}</b> 条</span>
      </div>
    </div>

    <div class="card">
      <div class="section-title">
        <h3><List :size="17" class="sec-ic" /> 记录列表</h3>
        <span class="muted">按时间倒序</span>
      </div>

      <!-- 桌面表格 -->
      <div class="table-scroll desktop-only">
        <table v-if="items.length" class="audit-table">
          <thead>
            <tr>
              <th style="width:150px">时间</th>
              <th style="width:110px">空间</th>
              <th style="width:110px">用户</th>
              <th style="width:72px">渠道</th>
              <th style="width:150px">动作</th>
              <th style="width:80px">结果</th>
              <th style="width:112px">重排 / 改写</th>
              <th style="width:140px">召回评分</th>
              <th style="width:130px">命中知识库</th>
              <th>详情</th>
              <th style="width:120px">来源 IP</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in items" :key="row.id">
              <td class="muted nowrap">{{ fmtTime(row.created_at) }}</td>
              <td class="muted nowrap" :title="row.team_name || '个人空间'">{{ row.team_name || '个人空间' }}</td>
              <td class="user-cell">
                <span class="mini-avatar">{{ (row.username || '?').slice(0, 1).toUpperCase() }}</span>
                <span class="user-name" :title="row.username || ''">{{ row.username || '—' }}</span>
              </td>
              <td>
                <span class="tag" :class="row.channel === 'mcp' ? 'amber' : row.channel === 'rest' ? '' : 'green'">
                  {{ row.channel === 'mcp' ? 'MCP' : row.channel === 'rest' ? 'REST' : 'WEB' }}
                </span>
              </td>
              <td>
                <code>{{ row.action }}</code>
                <div v-if="actionLabel(row.action)" class="act-cn" :title="actionDesc(row.action)">{{ actionLabel(row.action) }}</div>
              </td>
              <td>
                <span class="tag" :class="row.status === 'denied' ? 'red' : 'green'">
                  {{ row.status === 'denied' ? '已拒绝' : '成功' }}
                </span>
              </td>
              <td>
                <div v-if="isRecallAction(row)" class="track-tags">
                  <span class="tag" :class="isReranked(row) ? 'rr' : 'plain'" :title="isReranked(row) ? '本次检索经过重排序（精排分轨）' : '本次检索未经过重排序（融合分轨）'">
                    {{ isReranked(row) ? '已重排' : '未重排' }}
                  </span>
                  <span v-if="isRewritten(row)" class="tag rw" :title="rewriteNote(row)">已改写</span>
                </div>
                <span v-else class="muted">—</span>
              </td>
              <td class="score-cell">
                <template v-if="row.hit_count > 0">
                  <button
                    type="button"
                    class="score-btn"
                    :title="(isReranked(row) ? '已重排轨（精排分）。' : '未重排轨（粗排分）。') + '点击查看本次召回的片段与分数明细'"
                    @click="openRecall(row)"
                  >
                    <span class="score-line">
                      <span class="score-top">top {{ fmt(row.top_score) }}</span>
                      <span class="score-avg">均 {{ fmt(row.avg_score) }}</span>
                      <ChevronRight :size="13" class="score-go" />
                    </span>
                    <span class="score-sub" :title="isReranked(row) ? '低分按「已重排参考线」统计' : '低分按「未重排参考线」统计'">{{ row.hit_count }} 块命中<span v-if="row.low_count > 0" class="score-low"> · {{ row.low_count }} 低分</span></span>
                  </button>
                </template>
                <button
                  v-else-if="isRecallAction(row)"
                  type="button"
                  class="score-btn empty-hit"
                  title="查看本次召回详情"
                  @click="openRecall(row)"
                >
                  <span class="muted">无命中</span>
                  <ChevronRight :size="13" class="score-go" />
                </button>
                <span v-else class="muted">—</span>
              </td>
              <td class="target-cell">
                <span
                  v-if="row.kb_name"
                  class="target-kb"
                  @mouseenter="showKbTip($event, row)"
                  @mouseleave="hideKbTip"
                >
                  <BookOpen :size="13" /> <span class="kb-name">{{ row.kb_name }}</span>
                </span>
                <span v-else class="muted">—</span>
              </td>
              <td class="detail-cell" :title="row.detail || ''">{{ row.detail || '—' }}</td>
              <td class="muted ip-cell">{{ row.ip || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- 移动端卡片 -->
      <div v-if="items.length" class="mobile-only audit-cards">
        <div v-for="row in items" :key="row.id" class="a-card">
          <div class="ac-top">
            <span class="ac-time"><Clock :size="13" /> {{ fmtTime(row.created_at) }}</span>
            <span class="tag" :class="row.status === 'denied' ? 'red' : 'green'">
              {{ row.status === 'denied' ? '已拒绝' : '成功' }}
            </span>
          </div>
          <div class="ac-user">
            <span class="tag sm">{{ row.team_name || '个人空间' }}</span>
            <span class="mini-avatar">{{ (row.username || '?').slice(0, 1).toUpperCase() }}</span>
            <b>{{ row.username || '—' }}</b>
            <span class="tag sm" :class="row.channel === 'mcp' ? 'amber' : row.channel === 'rest' ? '' : 'green'">
              {{ row.channel === 'mcp' ? 'MCP' : row.channel === 'rest' ? 'REST' : 'WEB' }}
            </span>
          </div>
          <div class="ac-action">
            <code>{{ row.action }}</code>
            <span v-if="actionLabel(row.action)" class="act-cn" :title="actionDesc(row.action)">{{ actionLabel(row.action) }}</span>
            <template v-if="isRecallAction(row)">
              <span class="tag" :class="isReranked(row) ? 'rr' : 'plain'">{{ isReranked(row) ? '已重排' : '未重排' }}</span>
              <span v-if="isRewritten(row)" class="tag rw" :title="rewriteNote(row)">已改写</span>
            </template>
          </div>
          <div v-if="row.detail" class="ac-detail">{{ row.detail }}</div>
          <div v-if="row.hit_count > 0" class="ac-score">
            <span class="score-top">top {{ fmt(row.top_score) }}</span>
            <span class="score-avg">均 {{ fmt(row.avg_score) }}</span>
            <span class="score-sub">{{ row.hit_count }} 块命中<span v-if="row.low_count > 0" class="score-low"> · {{ row.low_count }} 低分</span></span>
          </div>
          <button v-if="isRecallAction(row)" type="button" class="ac-detail-btn" @click="openRecall(row)">
            {{ row.hit_count > 0 ? '查看召回片段与分数' : '查看召回明细（无命中）' }}
            <ChevronRight :size="14" />
          </button>
          <div
            v-if="row.kb_name"
            class="ac-kb"
            @mouseenter="showKbTip($event, row)"
            @mouseleave="hideKbTip"
            @click="showKbTip($event, row)"
          ><BookOpen :size="13" /> {{ row.kb_name }}</div>
          <div class="ac-ip"><MapPin :size="12" /> {{ row.ip || '—' }}</div>
        </div>
      </div>

      <div v-if="!items.length" class="empty" style="padding:30px">暂无符合条件的审计记录</div>

      <Pager
        :total="total"
        v-model:page="page"
        v-model:page-size="pageSize"
        :sizes="[15, 10, 20, 50, 100]"
      />
    </div>

    <!-- 命中知识库/文档浮层：可选中文本、可复制 -->
    <Teleport to="body">
      <div
        v-if="kbTip.show"
        class="kb-tip"
        :style="{ left: kbTip.x + 'px', top: kbTip.y + 'px' }"
        @mouseenter="onTipEnter"
        @mouseleave="hideKbTip"
      >
        <div class="kbt-head">
          <BookOpen :size="14" />
          <span class="kbt-kbname">{{ kbTip.kbName }}</span>
          <button class="kbt-copy" @click="copyKb" title="复制知识库名"><Copy :size="12" /> 库名</button>
        </div>
        <template v-if="kbTip.docs.length">
          <div class="kbt-label">命中文档（{{ kbTip.docs.length }}）</div>
          <div class="kbt-docs">
            <div v-for="(d, i) in kbTip.docs" :key="i" class="kbt-doc">
              <span class="kbt-doc-text" @click="copyDoc(d)">{{ d }}</span>
              <button class="kbt-doc-copy" @click="copyDoc(d)" title="复制文档名"><Copy :size="12" /></button>
            </div>
          </div>
          <button class="kbt-copy-all" @click="copyAllDocs"><Copy :size="12" /> 复制全部文档名</button>
        </template>
        <div v-else class="kbt-nodoc">该记录未记录具体文档名</div>
      </div>
    </Teleport>

    <AuditRecallDrawer :log-id="activeLogId" @close="activeLogId = null" />
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted, onActivated, onBeforeUnmount } from 'vue'
import { ShieldCheck, Search, RotateCcw, List, Clock, BookOpen, MapPin, Copy, ChevronRight } from 'lucide-vue-next'
import { get, toast } from '../api'
import { score, time as fmtTime, toUtc } from '../utils/format'

const fmt = (v) => score(v ?? 0, 3)
import { authState } from '../store'
import { scopeState, loadScopes } from '../composables/useScope'
import ScopeSwitch from '../components/layout/ScopeSwitch.vue'
import Pager from '../components/Pager.vue'
import DateRangePicker from '../components/DateRangePicker.vue'
import AuditRecallDrawer from '../components/AuditRecallDrawer.vue'

const isAdmin = computed(() => !!authState.user?.is_admin)
const caps = computed(() => authState.user?.capabilities || [])
const users = ref([])
// 空间范围改用全局选择器（scopeState），与概览/反馈共用同一份选择
// 管理员可看全部用户；普通用户有子用户时展示下拉，可查询自己创建的子用户
const showUserFilter = computed(() => isAdmin.value || users.value.length > 1)

const dateRange = ref({ start: '', end: '' })

const filters = reactive({
  user_id: '', channel: '', rerank: '', rewrite: '', action: '', status: '', keyword: '', kb_name: '', doc_name: '',
})
const applied = reactive({ ...filters, date_from: '', date_to: '' })

// 动作中文标签来自后端字典 GET /api/audit/actions（与 docs/审计动作.md 同源）；
// 这里的兜底表只在字典尚未加载完成 / 请求失败时使用。
const ACTION_FALLBACK = {
  qa_feedback: '提交/撤回反馈',
  feedback_handle: '处理反馈',
  feedback_reclassify: '改判反馈',
  feedback_to_eval: '差评转评测用例',
  tuning_apply: '应用调参建议',
  doc_update: '更新文档内容',
  eval_rebind: '重绑评测期望文档',
  mcp_access_update: '修改 MCP 访问白名单',
}
const actionDict = ref({})
async function loadActionDict() {
  try {
    const d = await get('/api/audit/actions', { silent: true })
    const m = {}
    for (const a of (d?.actions || [])) m[a.code] = a
    actionDict.value = m
  } catch { /* 字典加载失败时退回内置兜底表，不影响审计查询 */ }
}
function actionLabel(action) {
  const hit = actionDict.value[action]
  if (hit && hit.label) return hit.label
  return ACTION_FALLBACK[action] || ''
}
function actionDesc(action) {
  const hit = actionDict.value[action]
  return (hit && hit.desc) || ''
}
// 召回类动作（retrieve / ask）才有「是否重排」语义
function isRecallAction(row) {
  return row.action === 'retrieve' || row.action === 'ask'
}
// 该条记录是否走了重排序轨（retrieve / ask 且后端标记 rerank=1）
function isReranked(row) {
  return isRecallAction(row) && Number(row.rerank || 0) === 1
}
// 该条检索是否经过服务端问题改写（rewrite：0=未改写 / 1=低分兜底 / 2=总是改写）
function isRewritten(row) {
  return isRecallAction(row) && Number(row.rewrite || 0) > 0
}
function rewriteNote(row) {
  return Number(row.rewrite || 0) === 2
    ? '本题经过服务端问题改写（总是改写档位），可打开召回明细查看改写查询'
    : '本题经过服务端问题改写（低分兜底触发），可打开召回明细查看改写查询'
}
// 召回明细抽屉：点击某条 retrieve / ask 记录的评分区域打开
const activeLogId = ref(null)
function openRecall(row) {
  if (!row || !isRecallAction(row)) return
  activeLogId.value = row.id
}
function kbTitle(row) {
  if (!row.doc_names) return row.kb_name || ''
  return `${row.kb_name || '知识库'}\n命中文档：${row.doc_names}`
}

// ===== 命中知识库/文档浮层（可复制）=====
const kbTip = reactive({ show: false, x: 0, y: 0, kbName: '', docs: [] })
let tipTimer = null

function splitDocs(s) {
  if (!s) return []
  return String(s).split(/[、,，;；\n]/).map(x => x.trim()).filter(Boolean)
}
function showKbTip(e, row) {
  clearTimeout(tipTimer)
  const el = e.currentTarget
  const r = el.getBoundingClientRect()
  kbTip.kbName = row.kb_name || '知识库'
  kbTip.docs = splitDocs(row.doc_names)
  kbTip.x = Math.min(r.left, window.innerWidth - 330)
  kbTip.y = Math.min(r.bottom + 8, window.innerHeight - 240)
  if (kbTip.x < 8) kbTip.x = 8
  kbTip.show = true
}
function onTipEnter() {
  clearTimeout(tipTimer)
}
function hideKbTip() {
  clearTimeout(tipTimer)
  tipTimer = setTimeout(() => { kbTip.show = false }, 160)
}
function onGlobalClick(e) {
  // 点击浮层和触发元素之外的地方时立即关闭（移动端触屏主要靠这个关闭）
  if (!kbTip.show) return
  if (e.target.closest('.kb-tip') || e.target.closest('.target-kb') || e.target.closest('.ac-kb')) return
  clearTimeout(tipTimer)
  kbTip.show = false
}
async function copyText(text, label) {
  if (!text) return
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text)
    } else {
      const ta = document.createElement('textarea')
      ta.value = text
      ta.style.position = 'fixed'
      ta.style.opacity = '0'
      document.body.appendChild(ta)
      ta.select()
      document.execCommand('copy')
      document.body.removeChild(ta)
    }
    toast(`${label}已复制`, 'success')
  } catch {
    toast('复制失败，请手动选中文字复制', 'error')
  }
}
function copyKb() { copyText(kbTip.kbName, '知识库名') }
function copyDoc(d) { copyText(d, '文档名') }
function copyAllDocs() { copyText(kbTip.docs.join('\n'), '全部文档名') }

const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(15)
const loading = ref(false)

async function loadUsers() {
  try {
    const d = await get('/api/audit/users', { silent: true })
    users.value = d.items || []
  } catch {
    users.value = []
  }
}

async function load() {
  loading.value = true
  try {
    const data = await get('/api/audit/logs', {
      params: { ...applied, scope: scopeState.scope, page: page.value, page_size: pageSize.value },
    })
    items.value = data.items || []
    total.value = data.total || 0
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally {
    loading.value = false
  }
}

function apply() {
  Object.assign(applied, filters)
  // DateRangePicker 选的是本地时间，数据库 created_at 存 UTC，查询时转成 UTC
  applied.date_from = toUtc(dateRange.value?.start)
  applied.date_to = toUtc(dateRange.value?.end)
  page.value = 1
  load()
}

function reset() {
  Object.keys(filters).forEach(k => { filters[k] = '' })
  dateRange.value = { start: '', end: '' }
  apply()
}

// 全局空间切换后重新查询（首次加载前不触发，由 onActivated 走首取）
let activated = false
watch(() => scopeState.scope, (s) => {
  if (s && activated) apply()
})
watch([page, pageSize], () => load())
onMounted(() => {
  loadActionDict()
  document.addEventListener('click', onGlobalClick)
})
onActivated(async () => {
  if (!scopeState.ready) await loadScopes()
  await Promise.all([loadUsers(), load()])
  activated = true
})
onBeforeUnmount(() => {
  document.removeEventListener('click', onGlobalClick)
  clearTimeout(tipTimer)
})
</script>

<style scoped>
.head-ic, .sec-ic { color: var(--primary); }
.filter-card { padding: 18px 20px; }
.filter-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(158px, 1fr));
  gap: 12px 14px;
  align-items: end;
}
.filter-grid .field { min-width: 0; }
.filter-grid .field.field-range { grid-column: span 2; min-width: 300px; }
.field label { display: block; margin-bottom: 6px; font-size: 12px; color: var(--text-2); font-weight: 600; }
.field input, .field select { width: 100%; padding: 8px 10px; font-size: 13px; }
.field :deep(.scope-switch) { width: 100%; max-width: none; }
.field :deep(.ss-btn) { width: 100%; max-width: none; height: 36px; border-radius: 9px; font-size: 13px; }
.field :deep(.ss-label) { flex: 1 1 auto; text-align: left; }
.filter-actions { display: flex; align-items: center; gap: 10px; margin-top: 16px; padding-top: 14px; border-top: 1px solid var(--line-soft); }
.filter-actions button { min-width: 88px; }
.count-tag { margin-left: auto; color: var(--text-2); font-size: 13px; }
.count-tag b { color: var(--primary); }

.audit-table { table-layout: fixed; }
.audit-table th { padding: 11px 10px; }
.audit-table td { padding: 11px 10px; }
.audit-table code {
  font-size: 12px; padding: 3px 7px; border-radius: 6px;
  background: var(--line-soft); color: var(--text-2);
  display: inline-block; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; vertical-align: middle;
}
.user-cell { display: flex; align-items: center; gap: 7px; min-width: 0; }
.user-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mini-avatar {
  width: 24px; height: 24px; border-radius: 50%; flex-shrink: 0;
  background: linear-gradient(135deg, #7c6cf0, #a78bfa); color: #fff;
  display: inline-flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 700;
}
.nowrap { white-space: nowrap; }
.detail-cell {
  font-size: 12px; color: var(--text-2);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ip-cell { font-size: 12px; font-variant-numeric: tabular-nums; }
.score-cell { font-size: 11px; line-height: 1.5; }
.score-line { display: flex; align-items: center; gap: 6px; white-space: nowrap; }
.score-top { color: var(--primary); font-weight: 700; font-variant-numeric: tabular-nums; }
.score-avg { color: var(--muted); font-variant-numeric: tabular-nums; }
.score-sub { display: block; color: var(--muted); margin-top: 2px; white-space: nowrap; }
.score-low { color: #d08a1e; }
.score-go { color: var(--muted); flex-shrink: 0; transition: transform .15s, color .15s; }
.score-btn {
  display: inline-flex; flex-direction: column; align-items: flex-start;
  gap: 0; width: 100%; text-align: left; cursor: pointer;
  border: 1px solid transparent; background: transparent; border-radius: 9px;
  padding: 5px 6px; margin: -5px -6px; transition: background .15s, border-color .15s;
}
.score-btn:hover { background: var(--primary-soft); border-color: #d9d0ff; }
.score-btn:hover .score-go { color: var(--primary); transform: translateX(2px); }
.score-btn.empty-hit { flex-direction: row; align-items: center; justify-content: space-between; gap: 4px; font-size: 11px; }
.tag.rr { background: #e0f5f0; color: #0e7a5f; }
.tag.rw { background: #f3e8ff; color: #7e22ce; }
.tag.plain { background: #f2f3f8; color: #6b7390; }
.track-tags { display: flex; flex-wrap: wrap; gap: 4px; }
.ac-action { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.ac-action .tag.rr, .ac-action .tag.plain { font-size: 10px; padding: 1px 7px; border-radius: 9px; }
.ac-detail-btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 4px; width: 100%;
  border: 1px solid #d9d0ff; background: var(--primary-soft); color: var(--primary);
  border-radius: 9px; padding: 8px 10px; font-size: 12.5px; font-weight: 600; cursor: pointer;
}
.ac-detail-btn:active { background: #e6dfff; }
.target-cell { font-size: 12px; }
.target-kb { color: var(--primary); cursor: help; display: inline-flex; align-items: center; gap: 5px; max-width: 100%; }
.kb-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* ===== 移动端卡片（默认隐藏，窄屏显示）===== */
.audit-cards { display: none; gap: 12px; }
.a-card {
  border: 1px solid var(--line); border-radius: 13px; padding: 14px;
  background: #fff; box-shadow: var(--shadow); display: flex; flex-direction: column; gap: 9px;
}
.ac-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.ac-time { display: inline-flex; align-items: center; gap: 5px; color: var(--muted); font-size: 12px; font-variant-numeric: tabular-nums; }
.ac-user { display: flex; align-items: center; gap: 8px; font-size: 13px; }
.ac-user b { font-weight: 600; }
.tag.sm { font-size: 11px; padding: 2px 8px; }
.ac-action code { font-size: 12px; padding: 3px 8px; border-radius: 6px; background: var(--line-soft); color: var(--text-2); }
.act-cn { font-size: 11px; color: var(--muted); margin-top: 3px; white-space: nowrap; }
.ac-action .act-cn { margin-top: 0; }
.ac-detail { font-size: 12.5px; color: var(--text-2); line-height: 1.6; word-break: break-word; padding: 8px 10px; background: var(--line-soft); border-radius: 8px; }
.ac-score { display: flex; align-items: center; gap: 10px; font-size: 12px; }
.ac-kb { display: inline-flex; align-items: center; gap: 5px; color: var(--primary); font-size: 12px; }
.ac-ip { display: inline-flex; align-items: center; gap: 5px; color: var(--muted); font-size: 12px; font-variant-numeric: tabular-nums; }

@media (max-width: 860px) {
  .audit-cards { display: grid; }
  .filter-grid { grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 10px; }
  .filter-grid .field.field-range { grid-column: 1 / -1; min-width: 0; }
  .filter-actions button { flex: 1; }
  .count-tag { margin-left: 0; width: 100%; text-align: center; }
}
@media (max-width: 480px) {
  .filter-grid { grid-template-columns: 1fr 1fr; }
  .filter-grid .field.field-range { grid-column: 1 / -1; }
}

/* ===== 命中知识库/文档浮层（Teleport 到 body）===== */
.kb-tip {
  position: fixed; z-index: 9999; width: 320px; max-width: calc(100vw - 24px);
  background: #fff; border: 1px solid var(--line); border-radius: 12px;
  box-shadow: 0 12px 36px rgba(20,30,60,.2); padding: 13px 14px;
  font-size: 13px; color: var(--text);
}
.kbt-head { display: flex; align-items: center; gap: 7px; color: var(--primary); padding-bottom: 9px; border-bottom: 1px solid var(--line-soft); }
.kbt-kbname { font-weight: 700; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.kbt-copy { display: inline-flex; align-items: center; gap: 3px; border: 1px solid var(--line); background: #fff; color: var(--muted); border-radius: 7px; padding: 4px 8px; font-size: 11px; cursor: pointer; white-space: nowrap; }
.kbt-copy:hover { color: var(--primary); border-color: var(--primary); background: var(--primary-soft); }
.kbt-label { color: var(--muted); font-size: 12px; margin: 10px 0 6px; }
.kbt-docs { max-height: 180px; overflow-y: auto; user-select: text; }
.kbt-doc { display: flex; align-items: center; gap: 6px; padding: 5px 4px; border-radius: 6px; }
.kbt-doc:hover { background: var(--line-soft); }
.kbt-doc-text { flex: 1; min-width: 0; word-break: break-all; cursor: text; line-height: 1.4; }
.kbt-doc-copy { flex-shrink: 0; border: none; background: transparent; color: var(--primary); cursor: pointer; padding: 3px; display: inline-flex; border-radius: 5px; }
.kbt-doc-copy:hover { background: var(--primary-soft); }
.kbt-copy-all { display: inline-flex; align-items: center; gap: 5px; margin-top: 10px; width: 100%; justify-content: center; border: 1px solid var(--primary); background: var(--primary-soft); color: var(--primary); border-radius: 8px; padding: 7px; font-size: 12px; font-weight: 600; cursor: pointer; }
.kbt-copy-all:hover { background: var(--primary); color: #fff; }
.kbt-nodoc { color: var(--muted); padding: 12px 2px 2px; font-size: 12px; }
</style>
