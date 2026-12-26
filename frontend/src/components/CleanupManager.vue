<template>
  <div class="cleanup-wrap">
    <!-- 配置区 -->
    <div class="card fold-card">
      <div class="fold-head">
        <h3>🧹 自动清理设置</h3>
        <label class="big-toggle">
          <input type="checkbox" v-model="cfg.enabled" @change="dirty = true" />
          <span>{{ cfg.enabled ? '已启用' : '已关闭' }}</span>
        </label>
      </div>
      <div class="fold-body">
        <p class="t2 intro">按保留天数自动清理过期数据。数据库表按记录时间、文件按修改时间判定；文档本体与上传文件属于业务数据，不会被清理。</p>
        <div class="form-grid">
          <div class="field">
            <label>保留天数</label>
            <div class="inline-num">
              <input v-model.number="cfg.retention_days" type="number" min="1" max="3650" @change="dirty = true" />
              <span>天</span>
            </div>
            <span class="field-hint">仅清理超过该天数的数据；默认 7 天</span>
          </div>
          <div class="field">
            <label>每日执行时间</label>
            <input v-model="cfg.run_time" type="time" @change="dirty = true" />
            <span class="field-hint">每天到点自动执行一次（由统一调度器触发）；默认 03:00</span>
          </div>
        </div>

        <div class="target-block">
          <div class="target-head"><b>清理项目</b><span class="muted">勾选参与自动清理的项，关闭的项不会被删除</span></div>
          <div class="target-list">
            <label v-for="it in ov.items" :key="it.key" class="target-row">
              <input type="checkbox" v-model="cfg.targets[it.key]" @change="dirty = true" />
              <span class="target-name">{{ it.label }}</span>
              <span class="target-desc">{{ it.desc }}</span>
              <span class="target-meta">
                <b>{{ it.total }}</b> {{ it.kind === 'db' ? '条' : '个' }}
                <template v-if="it.size"> · {{ it.size }}</template>
              </span>
              <span class="target-expired" :class="{ hot: it.expired > 0 }">可清理 {{ it.expired }}</span>
            </label>
          </div>
          <div class="upload-note" v-if="ov.uploads">
            📁 上传文档文件（受保护，不参与清理）：{{ ov.uploads.files }} 个文件 · {{ ov.uploads.size }}
          </div>
        </div>

        <div class="save-bar">
          <button class="ghost" @click="load" :disabled="saving">放弃修改</button>
          <button class="primary" @click="save" :disabled="saving || !dirty">{{ saving ? '保存中…' : '保存设置' }}</button>
        </div>
      </div>
    </div>

    <!-- 立即清理区 -->
    <div class="card fold-card">
      <div class="fold-head"><h3>⚡ 手动清理</h3></div>
      <div class="fold-body">
        <p class="t2 intro">按当前设置预览将删除的数据，确认后立即执行。执行会写入一条清理审计记录。</p>
        <div class="manual-row">
          <button class="ghost" @click="doPreview" :disabled="busy">🔍 预览可清理数据</button>
          <button class="danger-btn" @click="doRun" :disabled="busy">{{ busy ? '处理中…' : '🗑 立即清理' }}</button>
          <span v-if="ov.cutoff" class="muted cutoff-hint">判定线：{{ fmtTime(ov.cutoff) }} 之前</span>
        </div>

        <div v-if="previewItems.length" class="preview-box">
          <div class="preview-title">预览结果（按当前设置）</div>
          <div v-for="p in previewItems" :key="p.key" class="preview-row">
            <span>{{ p.label }}</span>
            <b>{{ p.will_delete }} {{ p.unit }}</b>
            <span v-if="p.size" class="muted">{{ p.size }}</span>
          </div>
        </div>

        <div v-if="cfg.last_run" class="last-run">
          <div class="preview-title">上次清理 · {{ fmtTime(cfg.last_run) }}</div>
          <div class="muted">{{ cfg.last_result }}</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { get, post, put, toast, askConfirm } from '../api'
import { time as fmtTime } from '../utils/format'

const cfg = reactive({
  enabled: true, retention_days: 7, run_time: '03:00',
  targets: { audit_logs: true, qa_history: true, retrieval_tests: true, db_backups: true, log_files: true },
  last_run: '', last_result: '',
})
const ov = reactive({ items: [], uploads: null, cutoff: '', retention_days: 7 })
const previewItems = ref([])
const dirty = ref(false)
const saving = ref(false)
const busy = ref(false)

async function load() {
  try {
    const [overview, config] = await Promise.all([
      get('/api/admin/cleanup/overview'),
      get('/api/admin/cleanup/config'),
    ])
    Object.assign(cfg, config)
    Object.assign(ov, overview)
    dirty.value = false
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  }
}

async function save() {
  saving.value = true
  try {
    const r = await put('/api/admin/cleanup/config', {
      enabled: cfg.enabled,
      retention_days: cfg.retention_days,
      run_time: cfg.run_time,
      targets: { ...cfg.targets },
    })
    Object.assign(cfg, r)
    dirty.value = false
    const o = await get('/api/admin/cleanup/overview')
    Object.assign(ov, o)
    toast('清理设置已保存', 'success')
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally {
    saving.value = false
  }
}

async function doPreview() {
  busy.value = true
  try {
    const r = await post('/api/admin/cleanup/preview', {})
    previewItems.value = r.items || []
    if (!previewItems.value.length) toast('当前设置下没有可清理的数据', 'success')
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally {
    busy.value = false
  }
}

async function doRun() {
  const ok = await askConfirm(
    '将按当前保留天数与勾选项目删除过期数据，删除后不可恢复。确定立即执行清理？',
    '立即执行数据清理', '确认清理', true,
  )
  if (!ok) return
  busy.value = true
  try {
    const r = await post('/api/admin/cleanup/run', {})
    toast('清理完成：' + r.summary, 'success')
    previewItems.value = []
    await load()
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.cleanup-wrap { display: flex; flex-direction: column; gap: 16px; }
.fold-head { display: flex; justify-content: space-between; align-items: center; }
.fold-head h3 { font-size: 16px; }
.fold-body { margin-top: 16px; }
.intro { font-size: 12px; margin: 0 0 14px; line-height: 1.6; }
.big-toggle { display: flex; align-items: center; gap: 7px; font-size: 13px; cursor: pointer; padding: 5px 12px; border-radius: 20px; background: var(--line-soft); }
.big-toggle input { width: 16px; height: 16px; accent-color: var(--primary); }
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; max-width: 520px; }
.field label { display: block; margin-bottom: 6px; font-size: 13px; }
.field input[type="number"], .field input[type="time"] { padding: 8px 10px; border: 1px solid var(--line); border-radius: 8px; background: var(--card); color: var(--text); }
.inline-num { display: flex; align-items: center; gap: 8px; }
.inline-num input { width: 110px; }
.field-hint { display: block; color: var(--muted); font-size: 11px; margin-top: 5px; }
.target-block { margin-top: 22px; padding: 14px 16px; border: 1px solid var(--line); border-radius: 10px; background: var(--bg-soft, #fafaff); }
.target-head { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; margin-bottom: 10px; flex-wrap: wrap; }
.target-head b { font-size: 14px; }
.target-head .muted { font-size: 11px; }
.target-list { display: flex; flex-direction: column; gap: 7px; }
.target-row { display: grid; grid-template-columns: 20px 120px minmax(0, 1fr) auto auto; align-items: center; gap: 10px; padding: 9px 11px; border: 1px solid var(--line); border-radius: 8px; background: #fff; font-size: 12px; cursor: pointer; }
.target-row:hover { border-color: var(--primary); }
.target-row input { width: 15px; height: 15px; accent-color: var(--primary); }
.target-name { font-weight: 600; }
.target-desc { color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.target-meta { white-space: nowrap; color: var(--text); }
.target-expired { white-space: nowrap; padding: 2px 8px; border-radius: 10px; background: var(--line-soft); color: var(--muted); }
.target-expired.hot { background: #fdecea; color: #c0392b; }
.upload-note { margin-top: 12px; font-size: 12px; color: var(--muted); }
.save-bar { display: flex; justify-content: flex-end; gap: 10px; margin-top: 18px; }
.manual-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.danger-btn { background: #c0392b; color: #fff; border: none; padding: 8px 16px; border-radius: 8px; cursor: pointer; font-size: 13px; }
.danger-btn:disabled { opacity: 0.6; cursor: not-allowed; }
.cutoff-hint { font-size: 11px; }
.preview-box, .last-run { margin-top: 16px; padding: 12px 14px; border: 1px solid var(--line); border-radius: 9px; background: var(--bg-soft, #fafaff); }
.preview-title { font-size: 12px; font-weight: 600; margin-bottom: 8px; }
.preview-row { display: flex; gap: 10px; align-items: center; font-size: 12px; padding: 4px 0; }
.preview-row b { color: var(--primary); }
.last-run { margin-top: 12px; }
.last-run .muted { font-size: 11px; line-height: 1.5; }
@media (max-width: 900px) {
  .target-row { grid-template-columns: 20px 1fr auto; }
  .target-desc { display: none; }
}
</style>
