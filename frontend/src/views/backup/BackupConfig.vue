<template>
  <!-- 备份任务（原远程目标） -->
  <section class="card compact">
    <div class="card-head">
      <div>
        <h2>备份任务</h2>
        <p class="sub">每个任务 = 备份内容 + 存到哪里 + 何时备份。独立保存、独立定时、可单独立即备份。</p>
      </div>
      <div class="head-actions">
        <button class="ghost" @click="loadConfig"><RefreshCw :size="15" /> 重新载入</button>
        <button class="ghost" @click="openAddRemote"><Plus :size="15" /> 添加任务</button>
      </div>
    </div>
    <div class="sched-ctl">
      <span>定时备份：<b :class="sched.running ? 'on' : 'off'">{{ sched.running ? '已启用' : '未启用' }}</b></span>
      <button v-if="!sched.running" class="ghost" @click="startSched">启用定时备份</button>
      <button v-else class="ghost danger-text" @click="stopSched">停用定时备份</button>
      <span class="muted-txt">由统一调度器托管（与自动清理共用后台队列，无需单独守护进程）；任务里设了定时的才会触发</span>
    </div>
    <div v-if="sched.jobs.length || sched.running_jobs || sched.pending" class="sched-jobs">
      <div class="sj-head">
        <span>调度记录</span>
        <span class="sj-more">进行中 {{ sched.running_jobs || 0 }} · 排队 {{ sched.pending || 0 }}</span>
      </div>
      <div v-for="j in sched.jobs.slice(0, 6)" :key="j.id" class="sj-row">
        <span class="sj-kind">{{ j.kind_label || j.kind }}</span>
        <span class="sj-title" :title="j.error || j.summary || j.title">{{ j.title }}<template v-if="j.error">：{{ j.error }}</template><template v-else-if="j.summary"> · {{ j.summary }}</template></span>
        <span class="sj-status" :class="j.status">{{ jobStatusText(j.status) }}</span>
        <span class="sj-time">{{ fmtTime(j.finished_at || j.started_at || j.created_at, 'MM-DD HH:mm') }}</span>
      </div>
    </div>
    <div v-if="!cfg" class="empty">配置加载中…</div>
    <template v-else>
      <div class="remote-grid">
        <div v-for="(r, i) in cfg.remotes" :key="r._key || i" class="remote-card overview-card">
          <div class="remote-head">
            <div class="remote-title">
              <button type="button" :class="['switch', { on: r.enabled, off: !r.enabled }]" @click="toggleRemote(r, i)" :title="r.enabled ? '点击禁用' : '点击启用'"><span class="knob"></span></button>
              <b>{{ r.name || '未命名' }}</b>
            </div>
            <div class="ov-ops">
              <button class="mini" title="编辑此目标" @click="openEditRemote(i)"><Pencil :size="13" /></button>
              <button class="mini danger-text" title="删除此目标" @click="deleteRemote(i)"><Trash2 :size="13" /></button>
            </div>
          </div>
          <div class="ov-body">
            <div class="ov-row"><span class="ov-k">类型</span><span class="ov-v"><span class="type-tag">{{ typeLabel(r.type) }}</span></span></div>
            <div class="ov-row" v-if="overviewVal(r, 'address')"><span class="ov-k">目标地址</span><span class="ov-v" :title="overviewVal(r, 'address')">{{ overviewVal(r, 'address') }}</span></div>
            <div class="ov-row" v-if="overviewVal(r, 'dir')"><span class="ov-k">远程目录</span><span class="ov-v" :title="overviewVal(r, 'dir')">{{ overviewVal(r, 'dir') }}</span></div>
            <div class="ov-row"><span class="ov-k">备份内容</span><span class="ov-v" :title="contentLabel(r)">{{ contentLabel(r) }}</span></div>
            <div class="ov-row"><span class="ov-k">定时</span><span class="ov-v" :title="scheduleLabel(r)">{{ scheduleLabel(r) }}</span></div>
            <div class="ov-row" v-if="r.retention"><span class="ov-k">保留</span><span class="ov-v">{{ r.retention.max_count }} 份<span v-if="r.retention.max_days"> / {{ r.retention.max_days }} 天</span></span></div>
            <div class="test-result" v-if="testResults[r.name]">{{ testResults[r.name] }}</div>
          </div>
          <div class="remote-foot">
            <button class="mini primary" @click="runTask(i, r)" :disabled="runningTask === i"><Play :size="13" /> {{ runningTask === i ? '备份中…' : '立即备份' }}</button>
          </div>
        </div>
      </div>
      <div v-if="!cfg.remotes.length" class="empty">未配置备份任务。点击「添加任务」新增。</div>
    </template>
  </section>

  <RemoteTargetModal
    v-if="remoteForm"
    :form="remoteForm"
    :errors="formErrors"
    :saving="savingIdx !== -1"
    :testing="testingForm"
    :test-result="formTestResult"
    @close="closeRemoteForm"
    @pick-type="pickRemoteType"
    @save="saveRemoteForm"
    @test="testDraftRemote"
  />
</template>

<script setup>
import { ref, reactive, onMounted, onBeforeUnmount } from 'vue'
import { get, post, toast, askConfirm } from '../../api'
import { time as fmtTime } from '../../utils/format'
import { RefreshCw, Play, Plus, Pencil, Trash2 } from 'lucide-vue-next'
import RemoteTargetModal from './RemoteTargetModal.vue'
import {
  BASE, typeLabel, scheduleLabel, contentLabel, overviewVal, jobStatusText,
  backupFailDetail, backupOkMsg, validateRemoteForm, splitDavUrl, joinDavUrl,
} from './shared'

const cfg = ref(null)
const runningTask = ref(-1)
const savingIdx = ref(-1)
const testingForm = ref(false)
const formTestResult = ref('')
const testResults = reactive({})
const sched = reactive({ running: false, jobs: [], running_jobs: 0, pending: 0 })
const remoteForm = ref(null) // { editIndex, data }
const formErrors = ref({}) // 字段名 -> 提示，保存校验失败时标红

async function loadConfig() {
  try {
    cfg.value = await get(BASE + '/config')
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  }
}

async function loadSched() {
  try {
    const d = await get(BASE + '/scheduler', { silent: true })
    sched.running = !!(d && d.running)
    sched.jobs = (d && d.jobs) || []
    sched.running_jobs = (d && d.running_jobs) || 0
    sched.pending = (d && d.pending) || 0
  } catch {}
}

async function runTask(i, r) {
  const ok = await askConfirm(`立即执行备份任务「${r?.name || '未命名'}」？只备份该任务选中的数据源并上传到它的目标。`, '立即备份', '开始', false)
  if (!ok) return
  runningTask.value = i
  try {
    const d = await post(BASE + '/run-task', { index: i }, { silent: true })
    const data = d?.data || null
    const st = data?.status
    if (st === 'failed' || (d && d.ok === false && st !== 'partial')) {
      toast('备份失败：' + backupFailDetail(data, d?.error || '未知错误'), 'error')
    } else if (st === 'partial') {
      toast('备份部分成功：' + backupFailDetail(data, '部分目标失败'), 'error')
    } else if (data) {
      toast(backupOkMsg(data, '备份完成'), 'success')
    } else {
      toast('备份已完成，但未返回结果详情，请查看备份记录', 'info')
    }
  } catch (e) {
    toast('备份失败：' + (e?.message || '未知错误'), 'error')
  } finally {
    runningTask.value = -1
  }
}

let newRemoteSeq = 0
function blankRemote() {
  return {
    name: 'new-task-' + (++newRemoteSeq), type: 'local', enabled: true,
    retention: { max_count: 7, max_days: 0 },
    sources: { database: true, uploads: true },
    schedule: { mode: 'once', time: '03:00', interval_minutes: 0, run_on_start: false },
    path: '', endpoint: '', bucket: '', region: 'us-east-1',
    access_key: '', secret_key: '', path_style: true, prefix: '',
    host: '', port: 22, username: '', password: '', key_path: '', remote_dir: '', url: '',
    davHost: '', davPath: '',
  }
}
function openAddRemote() {
  formErrors.value = {}
  formTestResult.value = ''
  remoteForm.value = { editIndex: -1, data: blankRemote() }
}
function openEditRemote(i) {
  const r = cfg.value.remotes[i]
  formErrors.value = {}
  formTestResult.value = ''
  const base = blankRemote()
  base.name = ''  // 编辑时不带自增后缀
  remoteForm.value = {
    editIndex: i,
    data: JSON.parse(JSON.stringify({
      ...base, ...r,
      retention: { max_count: 7, max_days: 0, ...(r.retention || {}) },
      sources: {
        database: r.sources?.database != null ? r.sources.database : !!(r.sources?.sqlite || r.sources?.postgres || !r.sources),
        uploads: r.sources?.uploads != null ? r.sources.uploads : (r.sources?.files != null ? r.sources.files : true),
      },
      schedule: { mode: 'once', time: '03:00', interval_minutes: 0, run_on_start: false, ...(r.schedule || {}) },
    })),
  }
  if (r.type === 'webdav') {
    const parts = splitDavUrl(r.url)
    remoteForm.value.data.davHost = parts.host
    remoteForm.value.data.davPath = parts.path
  }
}
function closeRemoteForm() {
  if (savingIdx.value !== -1) return
  remoteForm.value = null
  formErrors.value = {}
}
function pickRemoteType(t) {
  // 切换类型仅改变 type，保留已填的通用字段，避免丢失
  if (remoteForm.value) {
    remoteForm.value.data.type = t
    formErrors.value = {}
  }
}
async function saveRemoteForm() {
  const f = remoteForm.value
  if (!f) return
  const errs = validateRemoteForm(f.data)
  if (Object.keys(errs).length) {
    formErrors.value = errs
    toast('请补全必填项后再保存', 'error')
    return
  }
  formErrors.value = {}
  const idx = f.editIndex
  savingIdx.value = idx
  try {
    const data = { ...f.data }
    delete data._key
    if (data.type === 'webdav') {
      data.url = joinDavUrl(data.davHost, data.davPath)
      delete data.davHost
      delete data.davPath
    }
    await post(BASE + '/remote/save', { index: idx, remote: data })
    toast(`已保存「${data.name || '未命名'}」`, 'success')
    remoteForm.value = null
    await loadConfig()
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally {
    savingIdx.value = -1
  }
}
async function toggleRemote(r, i) {
  // 概览卡片开关切换启用状态并即时单独保存该目标
  r.enabled = !r.enabled
  const data = { ...r }
  delete data._key
  try {
    await post(BASE + '/remote/save', { index: i, remote: data })
    toast(`已${r.enabled ? '启用' : '禁用'}「${r.name || '未命名'}」`, 'success')
  } catch (e) {
    r.enabled = !r.enabled
    /* 失败原因已由 api 层统一提示（含标题） */
  }
}

async function deleteRemote(i) {
  const name = cfg.value.remotes[i]?.name || '未命名'
  const ok = await askConfirm(`确认删除远程目标「${name}」？`, '删除目标', '删除', true)
  if (!ok) return
  try {
    await post(BASE + '/remote/delete', { index: i })
    toast('已删除', 'success')
    await loadConfig()
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  }
}

async function testDraftRemote() {
  const f = remoteForm.value
  if (!f) return
  // 先做必填校验，避免用空配置去连
  const errs = validateRemoteForm(f.data)
  if (Object.keys(errs).length) {
    formErrors.value = errs
    formTestResult.value = '✗ 请补全必填项后再测试'
    toast('请补全必填项后再测试', 'error')
    return
  }
  formErrors.value = {}
  testingForm.value = true
  formTestResult.value = '测试中…'
  try {
    // 带 probe：真正写入一个小文件再删除，测出写权限（否则只读列举会误报"正常"）
    const remote = { ...f.data }
    if (remote.type === 'webdav') {
      remote.url = joinDavUrl(remote.davHost, remote.davPath)
      delete remote.davHost
      delete remote.davPath
    }
    const d = await post(BASE + '/test-remote', { remote, probe: true })
    const data = d?.data || {}
    formTestResult.value = `✓ 连接正常，读写测试通过（已列出 ${data.listed ?? '—'} 个对象）`
    toast('远程连接正常', 'success')
  } catch (e) {
    // 后端已把错误精简成一句人话，直接展示
    formTestResult.value = '✗ ' + e.message
  } finally {
    testingForm.value = false
  }
}

async function startSched() {
  try {
    const d = await post(BASE + '/scheduler/start', {})
    const n = (d?.run_on_start_jobs || []).length
    toast(n ? `定时备份已启用，并立即执行 ${n} 个「启动时运行」的任务` : '定时备份已启用（由统一调度器托管）', 'success')
    setTimeout(loadSched, 800)
  } catch (e) { /* 失败原因已由 api 层统一提示（含标题） */ }
}
async function stopSched() {
  try {
    await post(BASE + '/scheduler/stop', {})
    toast('定时备份已停用', 'success')
    setTimeout(loadSched, 800)
  } catch (e) { /* 失败原因已由 api 层统一提示（含标题） */ }
}

let schedTimer = null
onMounted(() => {
  loadConfig()
  loadSched()
  // 调度状态与最近记录：轻量轮询（页面不可见时不请求）
  schedTimer = setInterval(() => { if (!document.hidden) loadSched() }, 15000)
})
onBeforeUnmount(() => { if (schedTimer) clearInterval(schedTimer) })
</script>

<style scoped>
.card { background: var(--card-bg, #fff); border: 1px solid var(--line); border-radius: 14px; padding: 22px 24px; margin-bottom: 18px; }
.card.compact { padding: 16px 18px; }
.card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; margin-bottom: 18px; }
.card.compact .card-head { margin-bottom: 12px; }
.card-head h2 { font-size: 16px; margin-bottom: 4px; }
.sub { font-size: 12.5px; color: var(--muted); line-height: 1.6; }
.head-actions { display: flex; gap: 8px; flex-shrink: 0; }
.head-actions button { display: inline-flex; align-items: center; gap: 6px; }
.empty { padding: 30px; text-align: center; color: var(--muted); font-size: 13px; }
.muted-txt { color: var(--muted); font-size: 12px; }

.sched-ctl { display: flex; align-items: center; gap: 12px; font-size: 12.5px; color: var(--text-2); margin-bottom: 14px; }
.sched-ctl b.on { color: #1a8a4a; }
.sched-ctl b.off { color: #d14343; }
.sched-jobs { border: 1px solid var(--line); border-radius: 10px; background: var(--line-soft); padding: 8px 12px; margin-bottom: 14px; font-size: 12px; color: var(--text-2); }
.sj-head { display: flex; justify-content: space-between; align-items: center; font-weight: 600; margin-bottom: 4px; }
.sj-more { font-weight: 400; color: var(--muted); }
.sj-row { display: flex; align-items: center; gap: 10px; padding: 3px 0; border-top: 1px dashed var(--line); min-width: 0; }
.sj-kind { flex: none; padding: 0 6px; border-radius: 6px; background: var(--card); border: 1px solid var(--line); font-size: 11px; color: var(--muted); }
.sj-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sj-status { flex: none; font-size: 11px; font-weight: 600; }
.sj-status.done { color: #1a8a4a; }
.sj-status.failed { color: #d14343; }
.sj-status.running { color: var(--primary); }
.sj-status.pending, .sj-status.cancelled { color: var(--muted); }
.sj-time { flex: none; color: var(--muted); font-size: 11px; font-variant-numeric: tabular-nums; }

/* 备份任务：正方形卡片，尺寸一致且随容器自适应（auto-fill 自动增减列数） */
/* 卡片内所有尺寸用 cqw，随卡片宽度等比缩放，框变大内容同步变大 */
.remote-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 14px; }
.remote-card { container-type: inline-size; border: 1px solid transparent; border-radius: 14px; padding: clamp(12px, 4.2cqw, 20px); min-width: 0; display: flex; flex-direction: column; aspect-ratio: 1 / 1; box-sizing: border-box; color: #fff; background: linear-gradient(140deg, #7c6ef0, #9b7bf5 55%, #b39bf8); text-shadow: 0 1px 2px rgba(70,35,140,.28); box-shadow: var(--shadow); transition: transform .18s, box-shadow .18s; }
.remote-card:hover { transform: translateY(-3px); box-shadow: 0 10px 24px rgba(49,46,129,.3), 0 20px 48px rgba(49,46,129,.22); }
.remote-card .mini { background: rgba(255,255,255,.14); border-color: transparent; color: #fff; }
.remote-card .mini:hover:not(:disabled) { background: rgba(255,255,255,.28); color: #fff; }
.remote-card .mini.primary { background: #5b3fd6; color: #fff; box-shadow: 0 2px 8px rgba(70,35,140,.25); }
.remote-card .mini.primary:hover:not(:disabled) { background: #4a30b8; color: #fff; opacity: 1; }
.remote-card .danger-text { color: #ffd9da !important; }
.remote-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: clamp(10px, 3.6cqw, 18px); }
.remote-title { display: flex; align-items: center; gap: clamp(8px, 2.8cqw, 14px); font-size: clamp(15px, 5cqw, 21px); min-width: 0; }
.remote-title b { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.switch { position: relative; flex-shrink: 0; width: clamp(44px, 15cqw, 60px); height: clamp(24px, 8cqw, 32px); border-radius: 20px; border: none; padding: 0; cursor: pointer; transition: background .2s; }
.switch.on { background: #1a8a4a; }
.switch.off { background: #d14343; }
.switch .knob { position: absolute; top: 3px; left: 3px; width: clamp(18px, 6.4cqw, 26px); height: clamp(18px, 6.4cqw, 26px); border-radius: 50%; background: #fff; box-shadow: 0 1px 2px rgba(0,0,0,.25); transition: transform .2s; }
.switch.on .knob { transform: translateX(calc(clamp(44px, 15cqw, 60px) - clamp(18px, 6.4cqw, 26px) - 6px)); }
.remote-foot { display: flex; gap: 8px; margin-top: auto; padding-top: clamp(10px, 3.6cqw, 18px); }
.remote-foot .mini { flex: 1; justify-content: center; }
/* 卡片内所有按钮随卡片缩放 */
.remote-card .mini { font-size: clamp(13px, 4.4cqw, 18px); padding: clamp(7px, 2.4cqw, 13px) clamp(9px, 3.2cqw, 16px); }
.ov-ops { display: flex; gap: clamp(6px, 2.2cqw, 12px); flex-shrink: 0; }
.ov-body { display: flex; flex-direction: column; gap: clamp(8px, 2.8cqw, 14px); flex: 1; overflow: hidden; }
.ov-row { display: flex; gap: clamp(8px, 2.8cqw, 14px); font-size: clamp(14px, 4.6cqw, 19px); align-items: baseline; }
.ov-k { color: rgba(255,255,255,.68); width: clamp(58px, 21cqw, 84px); flex-shrink: 0; text-align: right; }
.ov-v { color: #fff; flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ov-v .type-tag { display: inline-block; font-size: 11px; padding: 2px 9px; border-radius: 6px; font-weight: 600; background: #eef1f6; color: #4a5568; }
.remote-card .type-tag { display: inline-block; background: rgba(255,255,255,.2); color: #fff; font-size: clamp(13px, 4.2cqw, 17px); padding: clamp(2px, 0.7cqw, 4px) clamp(9px, 3.2cqw, 15px); border-radius: 20px; font-weight: 600; }
.test-result { font-size: clamp(12px, 4cqw, 16px); }
.test-result { margin-top: 8px; font-size: 11.5px; color: #fff; background: rgba(255,255,255,.16); padding: 6px 9px; border-radius: 6px; word-break: break-all; }

.mini { display: inline-flex; align-items: center; gap: 4px; padding: 5px 9px; font-size: 11px; border: 1px solid var(--line); background: var(--bg); border-radius: 6px; cursor: pointer; color: var(--text-2); }
.mini:hover { background: var(--line-soft); }
.mini.primary { background: var(--primary); color: #fff; border-color: transparent; }
.mini.primary:hover { opacity: .9; }
.danger-text { color: #d14343 !important; }
button:disabled { opacity: .5; cursor: not-allowed; }

@media (max-width: 720px) {
  .remote-grid { grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); }
  .card-head { flex-direction: column; }
}
</style>
