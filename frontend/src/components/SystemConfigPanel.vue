<template>
  <div class="card fold-card syscfg-card">
    <div class="fold-head">
      <h3><SlidersHorizontal :size="16" /> 系统参数
        <span class="sc-pill" title="接口响应 scope=global：全局生效，所有用户共用，仅管理员可改">全局 · 仅管理员</span>
      </h3>
      <div class="row" style="gap:6px">
        <span v-if="overCount" class="sc-count">{{ overCount }} 项已覆盖默认值</span>
        <button class="ghost small" @click="toggle">{{ open ? '收起' : '展开调整' }}</button>
      </div>
    </div>

    <div v-if="open" class="sc-body">
      <div v-if="loading" class="sc-empty">加载中…</div>
      <div v-else-if="loadError" class="sc-empty err">{{ loadError }} <button class="ghost small" @click="reload">重试</button></div>
      <template v-else-if="state">
        <p class="sc-intro">
          这一层是<strong>全局运行参数</strong>（融合权重、参考线、重排默认值、调优阈值、安全策略等），保存在数据库里，
          <strong>保存后立即生效、无需重启</strong>，全部用户共用。优先级：单次请求参数 &gt; 知识库级绑定 &gt; 个人设置 &gt;
          系统参数（本区）&gt; <code>.env</code> 默认值。
        </p>

        <div v-for="g in state.groups" :key="g.group" class="sc-group">
          <h4>{{ g.group }}</h4>
          <div class="sc-rows">
            <div v-for="it in g.items" :key="it.key" class="sc-row" :class="{ dirty: isDirty(it), sec: it.security }">
              <div class="sc-main">
                <div class="sc-label">
                  <span>{{ it.label }}</span>
                  <code>{{ it.key }}</code>
                  <span v-if="it.overridden" class="sc-tag over">已覆盖默认</span>
                  <span v-if="it.security" class="sc-tag sec">安全策略</span>
                  <span v-if="isDirty(it)" class="sc-tag dirty">未保存</span>
                </div>
                <div class="sc-desc">{{ it.desc }}</div>
                <div class="sc-meta">
                  默认值 <b>{{ show(it.default, it) }}</b> · 环境变量 <code>{{ it.env }}</code>
                </div>
              </div>
              <div class="sc-edit">
                <label v-if="it.type === 'bool'" class="sc-switch">
                  <input type="checkbox" v-model="draft[it.key]" />
                  <span>{{ draft[it.key] ? '开' : '关' }}</span>
                </label>
                <template v-else-if="it.type === 'host_list'">
                  <input class="sc-input wide" v-model="draft[it.key]" placeholder="逗号分隔，如 192.168.1.50:8010" />
                </template>
                <template v-else>
                  <input class="sc-input" :type="it.type === 'int' ? 'number' : 'number'" v-model="draft[it.key]"
                         :min="it.min" :max="it.max" :step="it.step || (it.type === 'float' ? 0.01 : 1)" />
                  <span class="sc-unit">{{ it.unit }}<template v-if="it.min !== null || it.max !== null">
                    （{{ it.min ?? '-∞' }} ~ {{ it.max ?? '+∞' }}）</template></span>
                </template>
                <button v-if="it.overridden" class="ghost small sc-reset" @click="resetOne(it)" :disabled="busy">恢复默认</button>
              </div>
            </div>
          </div>
        </div>

        <div class="sc-actions">
          <span v-if="dirtyList.length" class="sc-dirty-note">{{ dirtyList.length }} 项待保存：{{ dirtyList.map(d => d.key).join('、') }}</span>
          <button class="ghost" @click="reload" :disabled="busy">放弃修改</button>
          <button class="primary" @click="save" :disabled="busy || !dirtyList.length">
            {{ busy ? '处理中…' : '保存并立即生效' }}
          </button>
        </div>

        <div class="sc-extra">
          <div class="sc-hist">
            <div class="sc-extra-head">
              <h4>最近变更</h4>
              <button class="ghost small" @click="exportConfig">导出生效配置</button>
            </div>
            <div v-if="!state.history.length" class="sc-empty">还没有通过本页面修改过系统参数。</div>
            <div v-for="h in state.history" :key="h.id" class="sc-hrow">
              <span class="sc-htime">{{ fmtTime(h.at) }}</span>
              <span class="sc-hact">{{ actionText(h) }}</span>
              <span class="sc-hchg">{{ changesText(h) }}</span>
              <button class="ghost small" @click="rollback(h)" :disabled="busy">回滚到修改前</button>
            </div>
          </div>

          <details class="sc-envonly">
            <summary>仅环境变量可改 · 需重启（只读，共 {{ state.env_only.length }} 项）</summary>
            <div v-for="e in state.env_only" :key="e.env" class="sc-envrow">
              <code>{{ e.env }}</code>
              <span class="sc-envlabel">{{ e.label }}</span>
              <span class="sc-envnote">{{ e.note }}</span>
            </div>
            <p class="sc-note">这些参数在进程启动时就固化了（数据库路径、签名密钥、端口等），运行中修改没有意义，请改 <code>.env</code> 后重启服务。</p>
          </details>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { SlidersHorizontal } from 'lucide-vue-next'
import { get, put, post, toast } from '../api'
import { time as fmtTime } from '../utils/format'

const open = ref(false)
const loaded = ref(false)
const loading = ref(false)
const busy = ref(false)
const loadError = ref('')
const state = ref(null)
// 草稿：按 key 存用户正在编辑的值（仅 dirty 的项才会提交）
const draft = reactive({})

const overCount = computed(() => Object.keys(state.value?.overrides || {}).length)

function show(v, it) {
  if (it.type === 'bool') return v ? '开' : '关'
  if (it.type === 'host_list') return (v && v.length) ? v.join('、') : '（空）'
  if (v === '' || v === null || v === undefined) return '（空）'
  return `${v}${it.unit || ''}`
}
function toDraft(it) {
  if (it.type === 'host_list') return Array.isArray(it.value) ? it.value.join(', ') : String(it.value || '')
  return it.value
}
function normHost(s) {
  return String(s || '').split(/[,，\s]+/).map(x => x.trim()).filter(Boolean).join(',')
}
function isDirty(it) {
  if (!(it.key in draft)) return false
  const d = draft[it.key]
  if (it.type === 'host_list') return normHost(d) !== normHost((it.value || []).join(','))
  if (it.type === 'bool') return Boolean(d) !== Boolean(it.value)
  const dv = d === '' || d === null ? '' : Number(d)
  if (dv === '' || Number.isNaN(dv)) return String(d) !== String(it.value ?? '')
  return dv !== Number(it.value)
}
const dirtyList = computed(() => {
  const out = []
  for (const g of state.value?.groups || []) {
    for (const it of g.items) if (isDirty(it)) out.push(it)
  }
  return out
})

function fillDraft() {
  for (const g of state.value?.groups || []) {
    for (const it of g.items) draft[it.key] = toDraft(it)
  }
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const r = await get('/api/admin/config')
    state.value = r
    fillDraft()
    loaded.value = true
  } catch (e) {
    loadError.value = '加载失败'
  } finally {
    loading.value = false
  }
}

async function toggle() {
  open.value = !open.value
  if (open.value && !loaded.value && !loading.value) await load()
}
async function reload() { await load() }

function buildPayload() {
  const values = {}
  for (const it of dirtyList.value) {
    const d = draft[it.key]
    if (it.type === 'bool') values[it.key] = Boolean(d)
    else if (it.type === 'host_list') values[it.key] = normHost(d)
    else if (it.type === 'int') values[it.key] = Number(d)
    else values[it.key] = Number(d)
  }
  return values
}

async function save() {
  const values = buildPayload()
  const secKeys = dirtyList.value.filter(it => it.security).map(it => it.label)
  if (secKeys.length) {
    const ok = window.confirm(`以下安全策略将被修改：\n· ${secKeys.join('\n· ')}\n\n修改安全策略会改变访问边界，保存后立即对所有用户生效并写入审计日志。确认继续？`)
    if (!ok) return
  }
  busy.value = true
  try {
    const r = await put('/api/admin/config', { values })
    state.value = r.state
    fillDraft()
    const n = Object.keys(r.changed || {}).length
    toast(n ? `已保存 ${n} 项系统参数，立即生效` : '没有需要保存的改动', 'success')
  } catch (e) {
    /* 失败原因（范围校验等）已由 api 层统一提示 */
  } finally { busy.value = false }
}

async function resetOne(it) {
  busy.value = true
  try {
    const r = await post('/api/admin/config/reset', { keys: [it.key] })
    state.value = r.state
    fillDraft()
    toast(`「${it.label}」已恢复为 .env 默认值`, 'success')
  } catch (e) { /* 已提示 */ } finally { busy.value = false }
}

async function rollback(h) {
  if (!window.confirm(`回滚到 ${fmtTime(h.at)} 这次修改之前的状态？回滚本身也会记入变更历史。`)) return
  busy.value = true
  try {
    const r = await post('/api/admin/config/rollback', { id: h.id })
    state.value = r.state
    fillDraft()
    toast('已回滚', 'success')
  } catch (e) { /* 已提示 */ } finally { busy.value = false }
}

function actionText(h) {
  if (h.action === 'reset') return '恢复默认'
  if (String(h.action).startsWith('rollback')) return '回滚'
  return '修改'
}
function changesText(h) {
  const ch = h.changes || {}
  const keys = Object.keys(ch)
  if (!keys.length) return '无差异'
  const fmt = (v) => Array.isArray(v) ? (v.join(',') || '空') : (typeof v === 'boolean' ? (v ? '开' : '关') : String(v))
  const parts = keys.slice(0, 3).map(k => `${k}: ${fmt(ch[k].before)} → ${fmt(ch[k].after)}`)
  return parts.join('；') + (keys.length > 3 ? ` 等 ${keys.length} 项` : '')
}

async function exportConfig() {
  try {
    const data = await get('/api/admin/config/export')
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `kb-effective-config-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')}.json`
    a.click()
    URL.revokeObjectURL(url)
    toast('已导出当前生效配置（密钥已脱敏）', 'success')
  } catch (e) { /* 已提示 */ }
}

onMounted(async () => {
  // 预取一次拿到「已覆盖 N 项」，折叠时不展开
  try {
    const r = await get('/api/admin/config')
    state.value = r
    fillDraft()
    loaded.value = true
  } catch (e) { /* 首次展开时再重试 */ }
})
</script>

<style scoped>
.syscfg-card { margin-bottom: 16px; }
.sc-pill { margin-left: 4px; font-size: 11px; font-weight: 600; padding: 2px 9px; border-radius: 20px; color: var(--primary); background: var(--primary-soft); border: 1px solid var(--primary-2); white-space: nowrap; }
.sc-count { font-size: 12px; color: #a06a00; background: #fef6e7; border: 1px solid #fde3a7; padding: 2px 9px; border-radius: 20px; white-space: nowrap; }
.sc-body { margin-top: 14px; }
.sc-intro { font-size: 12.5px; color: var(--text-2); line-height: 1.7; background: #f8f9fe; border: 1px solid var(--line-soft); border-radius: 9px; padding: 10px 12px; margin-bottom: 14px; }
.sc-intro code, .sc-label code, .sc-meta code { font-size: 11.5px; padding: 1px 6px; border-radius: 5px; background: #eef0f6; color: #5b6478; }
.sc-empty { font-size: 12.5px; color: var(--muted); padding: 10px 0; }
.sc-empty.err { color: #c0392b; }
.sc-group { margin-bottom: 14px; }
.sc-group h4 { font-size: 13px; font-weight: 700; color: var(--text); margin-bottom: 6px; padding-left: 8px; border-left: 3px solid var(--primary); }
.sc-rows { border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }
.sc-row { display: flex; align-items: center; gap: 14px; padding: 10px 12px; border-bottom: 1px solid var(--line-soft); background: #fff; }
.sc-row:last-child { border-bottom: 0; }
.sc-row.sec { background: #fffdf8; }
.sc-row.dirty { background: #f5f9ff; }
.sc-main { flex: 1; min-width: 0; }
.sc-label { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; font-size: 13px; font-weight: 600; color: var(--text); }
.sc-desc { font-size: 12px; color: var(--text-2); line-height: 1.55; margin-top: 3px; }
.sc-meta { font-size: 11.5px; color: var(--muted); margin-top: 4px; }
.sc-tag { font-size: 10.5px; font-weight: 600; padding: 1px 7px; border-radius: 20px; }
.sc-tag.over { color: #a06a00; background: #fef3d9; }
.sc-tag.sec { color: #b3402f; background: #fdeeee; }
.sc-tag.dirty { color: #2b62c9; background: #e8f0ff; }
.sc-edit { flex: none; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
.sc-input { width: 108px; padding: 6px 8px; border: 1px solid var(--line); border-radius: 8px; font-size: 13px; }
.sc-input.wide { width: 240px; }
.sc-unit { font-size: 11.5px; color: var(--muted); }
.sc-switch { display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; color: var(--text-2); cursor: pointer; }
.sc-switch input { width: 16px; }
.sc-reset { flex: none; }
.sc-actions { display: flex; align-items: center; justify-content: flex-end; gap: 8px; padding: 4px 0 12px; border-bottom: 1px dashed var(--line); }
.sc-dirty-note { flex: 1; min-width: 0; font-size: 12px; color: #2b62c9; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sc-extra { padding-top: 12px; }
.sc-extra-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.sc-extra-head h4 { font-size: 13px; font-weight: 700; }
.sc-hrow { display: flex; align-items: center; gap: 10px; padding: 6px 0; border-bottom: 1px solid var(--line-soft); font-size: 12px; }
.sc-htime { flex: none; color: var(--muted); }
.sc-hact { flex: none; font-weight: 600; color: var(--text-2); }
.sc-hchg { flex: 1; min-width: 0; color: var(--text-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sc-envonly { margin-top: 14px; font-size: 12.5px; }
.sc-envonly summary { cursor: pointer; color: var(--text-2); font-weight: 600; }
.sc-envrow { display: flex; gap: 10px; align-items: baseline; padding: 5px 0; font-size: 12px; }
.sc-envrow code { flex: none; font-size: 11.5px; padding: 1px 6px; border-radius: 5px; background: #eef0f6; color: #5b6478; }
.sc-envlabel { flex: none; color: var(--text); }
.sc-envnote { color: var(--muted); }
.sc-note { margin-top: 8px; font-size: 12px; color: var(--muted); line-height: 1.6; }
@media (max-width: 900px) {
  .sc-row { flex-direction: column; align-items: stretch; }
  .sc-edit { justify-content: flex-start; }
}
</style>
