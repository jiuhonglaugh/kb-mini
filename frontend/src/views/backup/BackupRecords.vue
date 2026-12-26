<template>
  <!-- 备份记录 -->
  <section class="card">
    <div class="card-head">
      <div>
        <h2>备份记录</h2>
        <p class="sub">本地与全部远程目标的备份记录，按时间倒序。点击任意行查看该次备份日志。</p>
      </div>
      <div class="head-actions">
        <button class="ghost" @click="loadRecords" :disabled="loading"><RefreshCw :size="15" /> 刷新</button>
        <button class="primary" @click="doRun" :disabled="running">
          <Play :size="15" /> {{ running ? '备份中…' : '立即备份' }}
        </button>
      </div>
    </div>
    <div v-if="running" class="running-bar">
      <div class="spin"></div> 正在备份，远程上传可能耗时较久，请勿关闭页面…
    </div>
    <div v-if="!records.length && !loading && !running" class="empty">暂无备份记录，点击「立即备份」创建第一份。</div>

    <table v-if="records.length || running" class="rec-table">
      <thead>
        <tr>
          <th>时间</th>
          <th>任务名称</th>
          <th>备份类型</th>
          <th>存储类型</th>
          <th>备份大小</th>
          <th>状态</th>
          <th>目标地址</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="running" class="rec-running">
          <td>{{ nowText }}</td>
          <td>手动备份</td>
          <td>—</td>
          <td>—</td>
          <td>—</td>
          <td><span class="badge running">备份中</span></td>
          <td>正在写入各目标…</td>
          <td><span class="muted-txt">进行中</span></td>
        </tr>
        <tr v-for="r in records" :key="r.key" @click="openLog(r)" class="rec-row">
          <td class="rec-time">{{ fmtTime(r.created_at) }}</td>
          <td>{{ r.task_name }}</td>
          <td>{{ kindLabel(r.kinds) }}</td>
          <td><span class="type-tag" :class="r.target_type || r.scope">{{ typeLabel(r.target_type || r.scope) }}</span></td>
          <td>{{ fmtSize(r.size) }}</td>
          <td><span class="badge" :class="r.status">{{ statusLabel(r.status) }}</span></td>
          <td class="rec-addr">
            <span class="scope-tag" :class="r.scope">{{ scopeLabel(r) }}</span>
            <span class="addr-text" :title="r.address">{{ r.address || '—' }}</span>
          </td>
          <td class="rec-ops">
            <button class="mini" @click.stop="rerunRecord(r)" :disabled="runningTask !== -1"><Play :size="13" /> 立即备份</button>
            <button class="mini" @click.stop="openLog(r)"><FileText :size="13" /> 日志</button>
            <button class="mini" @click.stop="restoreInto(r)"><RotateCcw :size="13" /> 恢复</button>
          </td>
        </tr>
      </tbody>
    </table>
  </section>

  <BackupLogModal v-if="logRecord" :record="logRecord" @close="logRecord = null" />
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { get, post, toast, askConfirm } from '../../api'
import { size as fmtSize, time as fmtTime } from '../../utils/format'
import { RefreshCw, Play, RotateCcw, FileText } from 'lucide-vue-next'
import BackupLogModal from './BackupLogModal.vue'
import {
  BASE, statusLabel, kindLabel, typeLabel, scopeLabel, backupFailDetail, backupOkMsg,
} from './shared'

const emit = defineEmits(['restore'])

const records = ref([])
const loading = ref(false)
const running = ref(false)
const nowText = ref('')
const runningTask = ref(-1)
const logRecord = ref(null)

async function loadRecords() {
  loading.value = true
  try {
    const d = await get(BASE + '/records')
    records.value = d?.data || []
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally {
    loading.value = false
  }
}

async function doRun() {
  const ok = await askConfirm('立即执行一次备份？远程上传可能耗时较久。', '开始备份', '开始', false)
  if (!ok) return
  running.value = true
  nowText.value = fmtTime(new Date().toISOString())
  try {
    const d = await post(BASE + '/run', {}, { silent: true })
    const data = d?.data || null
    const st = data?.status
    if (st === 'failed' || (d && d.ok === false && st !== 'partial')) {
      toast('备份失败：' + backupFailDetail(data, d?.error || '未知错误'), 'error')
    } else if (st === 'partial') {
      toast('备份部分成功：' + backupFailDetail(data, '部分目标失败'), 'error')
    } else if (data) {
      toast(backupOkMsg(data), 'success')
    } else {
      toast('备份已完成，但未返回结果详情，请查看备份记录', 'info')
    }
    await loadRecords()
  } catch (e) {
    toast('备份失败：' + (e?.message || '未知错误'), 'error')
  } finally {
    running.value = false
  }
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
    await loadRecords()
  } catch (e) {
    toast('备份失败：' + (e?.message || '未知错误'), 'error')
  } finally {
    runningTask.value = -1
  }
}

async function rerunRecord(r) {
  // 从任务名解析出目标：立即备份-XXX / 定时备份-XXX（按需读取最新任务配置）
  const name = (r.task_name || '').replace(/^(立即备份|定时备份)-/, '')
  let cfg = null
  try {
    cfg = await get(BASE + '/config')
  } catch (e) {
    return
  }
  const idx = cfg?.remotes?.findIndex(x => x.name === name) ?? -1
  if (idx < 0) {
    toast('该记录无法对应到当前任务（可能任务已改名或删除），请在备份配置里手动执行', 'error')
    return
  }
  await runTask(idx, cfg.remotes[idx])
}

function openLog(r) {
  logRecord.value = r
}

function restoreInto(r) {
  logRecord.value = null
  emit('restore', r.run_id)
}

onMounted(loadRecords)
</script>

<style scoped>
.card { background: var(--card-bg, #fff); border: 1px solid var(--line); border-radius: 14px; padding: 22px 24px; margin-bottom: 18px; }
.card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; margin-bottom: 18px; }
.card-head h2 { font-size: 16px; margin-bottom: 4px; }
.sub { font-size: 12.5px; color: var(--muted); line-height: 1.6; }
.head-actions { display: flex; gap: 8px; flex-shrink: 0; }
.head-actions button { display: inline-flex; align-items: center; gap: 6px; }
.empty { padding: 30px; text-align: center; color: var(--muted); font-size: 13px; }

.running-bar { display: flex; align-items: center; gap: 10px; padding: 12px 14px; background: #eef2ff; color: #4f46e5; border-radius: 9px; font-size: 13px; margin-bottom: 14px; }
.spin { width: 15px; height: 15px; border-radius: 50%; border: 2px solid #c7d2fe; border-top-color: #4f46e5; animation: spin .8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

/* 备份记录表格 */
.rec-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.rec-table th { text-align: left; padding: 10px 10px; color: var(--muted); font-weight: 600; font-size: 11.5px; border-bottom: 1px solid var(--line); white-space: nowrap; }
.rec-table td { padding: 11px 10px; border-bottom: 1px solid var(--line-soft, var(--line)); vertical-align: middle; }
.rec-row { cursor: pointer; }
.rec-row:hover { background: var(--line-soft); }
.rec-running { background: #f5f7ff; }
.rec-time { font-family: monospace; color: var(--text-2); white-space: nowrap; }
.rec-addr { max-width: 320px; }
.scope-tag { display: inline-block; font-size: 10px; padding: 1px 7px; border-radius: 10px; margin-right: 6px; font-weight: 600; }
.scope-tag.local { background: #e7f0ff; color: #2f6fd0; }
.scope-tag.remote { background: #f0e9ff; color: #7c4fc0; }
.type-tag { display: inline-block; font-size: 11px; padding: 2px 9px; border-radius: 6px; font-weight: 600; background: #eef1f6; color: #4a5568; }
.type-tag.local { background: #e7f0ff; color: #2f6fd0; }
.type-tag.s3 { background: #fff1e0; color: #b5651d; }
.type-tag.ssh { background: #e7f7ee; color: #1a8a4a; }
.type-tag.webdav { background: #f0e9ff; color: #7c4fc0; }
.addr-text { color: var(--text-2); font-size: 11.5px; word-break: break-all; }
.rec-ops { white-space: nowrap; }
.rec-ops .mini { margin-right: 5px; }
.muted-txt { color: var(--muted); font-size: 12px; }
.badge { font-size: 11px; padding: 2px 9px; border-radius: 20px; font-weight: 600; white-space: nowrap; }
.badge.ok { background: #e7f7ee; color: #1a8a4a; }
.badge.partial { background: #fff4e0; color: #b7791f; }
.badge.failed { background: #fdeaea; color: #d14343; }
.badge.running { background: #e7f0ff; color: #2f6fd0; }
.mini { display: inline-flex; align-items: center; gap: 4px; padding: 5px 9px; font-size: 11px; border: 1px solid var(--line); background: var(--bg); border-radius: 6px; cursor: pointer; color: var(--text-2); }
.mini:hover { background: var(--line-soft); }
button:disabled { opacity: .5; cursor: not-allowed; }

@media (max-width: 720px) {
  .card-head { flex-direction: column; }
  .rec-table { font-size: 11.5px; }
}
</style>
