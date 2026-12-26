<template>
  <div class="modal-mask" @click.self="$emit('close')">
    <div class="modal">
      <div class="modal-head">
        <h3>备份日志 · {{ record.task_name }}</h3>
        <button class="mini" @click="$emit('close')">关闭</button>
      </div>
      <div class="modal-meta">
        <span>时间：{{ fmtTime(record.created_at) }}</span>
        <span>状态：<b :class="record.status">{{ statusLabel(record.status) }}</b></span>
        <span>目标：{{ scopeLabel(record) }} · {{ record.address }}</span>
      </div>
      <div class="log-lines">
        <template v-if="record.logs && record.logs.length">
          <div v-for="(line, idx) in record.logs" :key="idx" class="log-line">
            <span class="ln">{{ idx + 1 }}</span><span>{{ line }}</span>
          </div>
        </template>
        <div v-else class="muted-txt" style="padding:14px">该记录无详细日志（历史备份或信息未记录）。</div>
        <div v-if="record.error" class="log-line err-line"><span class="ln">!</span><span>{{ record.error }}</span></div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { time as fmtTime } from '../../utils/format'
import { statusLabel, scopeLabel } from './shared'

defineProps({
  record: { type: Object, required: true },
})
defineEmits(['close'])
</script>

<style scoped>
.mini { display: inline-flex; align-items: center; gap: 4px; padding: 5px 9px; font-size: 11px; border: 1px solid var(--line); background: var(--bg); border-radius: 6px; cursor: pointer; color: var(--text-2); }
.mini:hover { background: var(--line-soft); }
.muted-txt { color: var(--muted); font-size: 12px; }

/* 日志弹窗 */
.modal-mask { position: fixed; inset: 0; background: rgba(0,0,0,.4); display: flex; align-items: center; justify-content: center; z-index: 100; padding: 20px; }
.modal { background: var(--card-bg, #fff); border-radius: 13px; width: min(720px, 100%); max-height: 80vh; display: flex; flex-direction: column; overflow: hidden; }
.modal-head { display: flex; justify-content: space-between; align-items: center; padding: 16px 20px; border-bottom: 1px solid var(--line); }
.modal-head h3 { font-size: 15px; }
.modal-meta { display: flex; flex-wrap: wrap; gap: 16px; padding: 12px 20px; font-size: 12px; color: var(--text-2); background: var(--line-soft); }
.modal-meta b.ok { color: #1a8a4a; } .modal-meta b.failed { color: #d14343; } .modal-meta b.partial { color: #b7791f; } .modal-meta b.running { color: #2f6fd0; }
.log-lines { padding: 12px 20px; overflow: auto; font-family: monospace; font-size: 12px; }
.log-line { display: flex; gap: 10px; padding: 3px 0; color: var(--text-2); }
.log-line .ln { color: var(--muted); min-width: 18px; text-align: right; }
.log-line.err-line { color: #d14343; }
</style>
