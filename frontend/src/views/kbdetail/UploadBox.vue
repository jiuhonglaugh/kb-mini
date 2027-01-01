<template>
          <div v-if="!canEdit" class="readonly-notice">👁 当前为只读访问：可检索与查看允许的内容；上传、批量导入、编辑、重建与删除均已禁用。</div>
          <div v-else>
            <div
              class="drop-zone"
              :class="{ dragging: dragging, busy: uploading }"
              @click="triggerFile"
              @dragover.prevent="dragging = true"
              @dragleave.prevent="dragging = false"
              @drop.prevent="onDrop"
            >
              <div class="drop-icon">⬆</div>
              <div class="drop-main">点击选择文件，或将文件拖拽到此处</div>
              <div class="drop-sub">支持 PDF / DOCX / Markdown / TXT / CSV / JSON / HTML / XML / YAML / 图片，可多选批量上传；扫描件与图片走 OCR；不支持的类型（如旧版 .doc）会被拦下并提示</div>
            </div>
            <div class="import-bar">
              <span class="hint">飞书 / 语雀 / Confluence 导出的压缩包可整包导入，自动保留目录层级</span>
              <button class="ghost" @click="openZipImport" :disabled="uploading">📦 批量导入 ZIP</button>
            </div>
          </div>

          <div v-if="pendingFiles.length" class="pending">
            <div class="row">
              <span class="t2">待上传 {{ pendingFiles.length }} 个文件：</span>
              <div class="spacer"></div>
              <button class="ghost" @click="pendingFiles = []">清空</button>
            </div>
            <div class="file-chips">
              <span class="file-chip" v-for="(f, i) in pendingFiles" :key="i">{{ f.name }}</span>
            </div>
            <button class="primary" @click="uploadBatch" :disabled="uploading">
              {{ uploading ? '向量化中…' : `上传并入库 (${pendingFiles.length})` }}
            </button>
          </div>

          <div v-if="uploading || (task && (task.status === 'done' || task.status === 'failed' || task.status === 'cancelled'))" class="progress-box">
            <div class="row">
              <span class="t2">{{ task?.message || '准备中…' }}</span>
              <div class="spacer"></div>
              <b>{{ Math.round((task?.overall || 0) * 100) }}%</b>
            </div>
            <div class="progress-track" style="margin: 10px 0">
              <div class="progress-fill" :class="{ stopped: task?.status === 'cancelled' }" :style="{ width: ((task?.overall || 0) * 100) + '%' }"></div>
            </div>
            <div class="row" v-if="task?.current_file">
              <span class="hint">当前：{{ task.current_file }}</span>
              <div class="spacer"></div>
              <span class="hint">文件 {{ task.done_files }}/{{ task.total_files }}</span>
            </div>
            <div class="row" style="margin-top: 8px" v-if="uploading && task?.status !== 'cancelled'">
              <div class="spacer"></div>
              <button class="danger stop-btn" @click="stopTask" :disabled="stopping">
                {{ stopping ? '停止中…' : '■ 停止向量化' }}
              </button>
            </div>
            <div v-if="task?.skipped?.length" class="skipped-box">
              <b>已跳过 {{ task.skipped.length }} 个文件：</b>
              <div v-for="(s, i) in task.skipped.slice(0, 10)" :key="i" class="skipped-line">{{ s.name }} — {{ s.reason }}</div>
              <div v-if="task.skipped.length > 10" class="hint">…其余 {{ task.skipped.length - 10 }} 个已省略</div>
            </div>
            <div v-if="task?.results?.some(r => r.status === 'failed')" class="result-error-box">
              <b>失败明细（未向量化）：</b>
              <div v-for="(r, i) in task.results.filter(r => r.status === 'failed').slice(0, 10)" :key="i" class="result-error-line">
                {{ r.filename }} — {{ r.error || '未知错误' }}
              </div>
              <div v-if="task.results.filter(r => r.status === 'failed').length > 10" class="hint">
                …其余 {{ task.results.filter(r => r.status === 'failed').length - 10 }} 个已省略
              </div>
            </div>
          </div>
</template>

<script setup>
import { useKb } from './context'

const {
  canEdit, dragging, uploading, triggerFile, onDrop, openZipImport, pendingFiles,
  uploadBatch, task, stopping, stopTask,
} = useKb()
</script>

<style scoped>
.readonly-notice { margin-bottom: 14px; font-size: 13px; color: var(--text-2); background: var(--line-soft); border: 1px solid var(--line); border-radius: 9px; padding: 10px 12px; }
.drop-zone {
  border: 2px dashed var(--line); border-radius: 12px; padding: 26px; text-align: center;
  cursor: pointer; transition: all .2s; background: #fafbff;
}
.drop-zone:hover, .drop-zone.dragging { border-color: var(--primary-2); background: var(--primary-soft); }
.drop-zone.busy { pointer-events: none; opacity: .7; }
.drop-icon { font-size: 28px; color: var(--primary); }
.drop-main { font-weight: 600; margin: 8px 0 4px; }
.drop-sub { color: var(--muted); font-size: 12px; }
.import-bar { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 8px; flex-wrap: wrap; }
.import-bar .hint { margin: 0; }
.skipped-box { margin-top: 10px; padding: 8px 10px; background: #fffbeb; border: 1px solid #fde68a; border-radius: 8px; font-size: 12px; color: #92400e; }
.skipped-line { margin-top: 3px; word-break: break-all; }
.result-error-box { margin-top: 10px; padding: 8px 10px; background: #fef2f2; border: 1px solid #fecaca; border-radius: 8px; font-size: 12px; color: #b91c1c; }
.result-error-line { margin-top: 3px; word-break: break-all; }
.pending { margin-top: 14px; }
.file-chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0; }
.file-chip { background: var(--line-soft); border-radius: 6px; padding: 4px 10px; font-size: 12px; color: var(--text-2); }
.progress-box { margin-top: 16px; padding: 14px; background: var(--primary-soft); border-radius: 10px; }
.progress-fill.stopped { background: #9aa2b5; }
.stop-btn { padding: 6px 14px; font-size: 12px; }
</style>
