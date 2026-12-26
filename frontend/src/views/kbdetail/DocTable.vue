<template>
          <div class="batch-bar" v-if="docs.length && selectedDocs.size">
              <span class="batch-count">已选 {{ selectedDocs.size }} 个</span>
              <button class="ghost" @click="selectedDocs = new Set()">取消选择</button>
              <button v-if="canDownload" @click="batchDownload" :disabled="batchBusy">⬇ 批量下载</button>
              <button v-if="canEdit" @click="batchReindex" :disabled="batchBusy">⟳ 批量重建</button>
              <button v-if="canEdit" class="danger" @click="batchDelete" :disabled="batchBusy">批量删除</button>
          </div>

          <div class="doc-filter">
            <div class="df-search">
              <input v-model="docQuery" placeholder="🔎 按文件名筛选" @input="onDocQueryInput" @keyup.enter="applyDocFilter" />
              <button v-if="docQuery" class="df-clear" title="清空文件名筛选" @click="docQuery = ''; applyDocFilter()">×</button>
            </div>
            <select v-model="docStatus" class="df-status" title="按处理状态筛选" @change="applyDocFilter">
              <option value="">全部状态</option>
              <option value="ready">就绪</option>
              <option value="pending">待处理 / 失败</option>
            </select>
            <button v-if="docFilterActive" class="ghost small" @click="clearDocFilter">重置筛选</button>
            <span v-if="docFilterActive" class="hint df-count">命中 {{ docsTotal }} 个</span>
          </div>

          <div class="table-scroll" v-if="docs.length">
          <table style="margin-top: 10px; min-width: 560px">
            <thead><tr>
              <th style="width:34px"><input type="checkbox" :checked="allDocsSelected" @change="toggleAllDocs" title="全选本页" /></th>
              <th>文件名</th><th>状态</th><th>切块</th><th style="text-align:right">操作</th>
            </tr></thead>
            <tbody>
              <tr v-for="d in docs" :key="d.id" :class="{ 'row-active': activeDocId === d.id }">
                <td><input type="checkbox" :checked="selectedDocs.has(d.id)" @change="toggleDoc(d.id)" /></td>
                <td>{{ d.filename }}</td>
                <td>
                  <span class="tag" :class="d.status === 'ready' ? 'green' : 'red'">{{ d.status }}</span>
                  <span v-if="d.error" class="hint" :title="d.error"> ⚠</span>
                </td>
                <td>{{ d.chunk_count }}</td>
                <td>
                  <div class="row" style="justify-content:flex-end; flex-wrap:wrap">
                    <button v-if="docCan(d, 'can_read')" @click="viewSource(d)">预览</button>
                    <button v-if="docCan(d, 'can_read')" @click="viewChunks(d)">切块</button>
                    <a v-if="docCan(d, 'can_download')" class="btn-link" :href="`/api/documents/${d.id}/download`" target="_blank" rel="noopener">下载</a>
                    <button v-if="docCan(d, 'can_edit')" @click="reindex(d)" :disabled="!!reindexStatus[d.id] && reindexStatus[d.id].running">
                      {{ reindexStatus[d.id]?.running ? '重建中' : '重建' }}
                    </button>
                    <button v-if="docCan(d, 'can_edit')" @click="pickUpdateDoc(d)" :disabled="updatingDoc === d.id || (!!reindexStatus[d.id] && reindexStatus[d.id].running)" title="用新文件覆盖更新这篇文档：文档 ID 不变，历史问答的来源定位与评测用例的期望文档继续有效">更新内容</button>
                    <button v-if="docCan(d, 'can_edit')" class="danger" @click="removeDoc(d)">删除</button>
                  </div>
                  <div v-if="reindexStatus[d.id]?.running" class="reindex-progress">
                    <div class="reindex-track">
                      <div class="reindex-fill" :style="{ width: (reindexStatus[d.id].progress*100)+'%' }"></div>
                    </div>
                    <span class="reindex-pct">{{ Math.round(reindexStatus[d.id].progress*100) }}%</span>
                    <button class="danger stop-btn-mini" @click="stopReindex(d.id)" :disabled="reindexStatus[d.id].stopping" title="停止重建">■</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
          </div>
          <div v-else class="empty" style="padding: 28px">
            <div class="emoji">📂</div>{{ docFilterActive ? '没有匹配当前筛选的文档，试试换个关键词或重置筛选' : '还没有文档，上传一些资料开始吧' }}
            <div class="empty-actions">
              <button v-if="docFilterActive" class="secondary small" @click="clearDocFilter">重置筛选</button>
              <button v-else-if="canEdit" class="primary small" @click="triggerFile">＋ 上传文档</button>
            </div>
          </div>
          <Pager v-if="docsTotal" :total="docsTotal" v-model:page="docPage" v-model:page-size="docPageSize" @change="loadDocs" />
</template>

<script setup>
import Pager from '../../components/Pager.vue'
import { useKb } from './context'

const ctx = useKb()
const {
  docs, docsTotal, docPage, docPageSize, loadDocs, docQuery, docStatus, docFilterActive,
  onDocQueryInput, applyDocFilter, clearDocFilter, selectedDocs, toggleDoc, toggleAllDocs, allDocsSelected,
  activeDocId, batchDownload, batchDelete, batchBusy, canDownload, canEdit, docCan, viewSource, viewChunks,
  reindexStatus, reindexDoc: reindex, pickUpdateDoc, updatingDoc, removeDoc, stopReindex, triggerFile,
} = ctx

function batchReindex() {
  const ids = [...selectedDocs.value]
  if (!ids.length) return
  const fileNames = docs.value.filter(d => ids.includes(d.id)).map(d => d.filename)
  ctx.openBatchRebuild(ids, fileNames)
}
</script>

<style scoped>
.row-active { background: var(--primary-soft); }
.btn-link { color: var(--primary); font-size: 13px; font-weight: 600; text-decoration: none; padding: 6px 10px; border: 1px solid var(--line); border-radius: 8px; }
.btn-link:hover { background: var(--primary-soft); text-decoration: none; }
table input[type=checkbox] { width: 15px; height: 15px; cursor: pointer; margin: 0; accent-color: var(--primary); }
.batch-bar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-top: 16px; padding: 8px 10px; background: var(--line-soft); border-radius: 9px; }
.batch-bar button { font-size: 12px; padding: 6px 11px; }
.batch-count { font-size: 12px; font-weight: 600; color: var(--primary); }
.stop-btn-mini { padding: 2px 8px; font-size: 12px; line-height: 1.4; }
/* 单文档/批量重建进度条：更高、带百分比、渐变高亮，便于看清 */
.reindex-progress { display: flex; align-items: center; gap: 8px; margin-top: 8px; min-width: 180px; }
.reindex-track { flex: 1; height: 12px; background: #e6eaf3; border: 1px solid var(--line); border-radius: 7px; overflow: hidden; box-shadow: inset 0 1px 2px rgba(20,30,60,.12); }
.reindex-fill { height: 100%; background: linear-gradient(90deg, #6366f1, #22c1a4); border-radius: 6px; transition: width .3s ease; }
.reindex-pct { min-width: 38px; text-align: right; font-size: 12px; font-weight: 700; color: var(--primary); font-variant-numeric: tabular-nums; }
/* 文档筛选条：文件名关键词 + 处理状态 */
.doc-filter { display: flex; align-items: center; gap: 8px; margin-top: 10px; flex-wrap: wrap; }
.df-search { position: relative; flex: 1; min-width: 160px; display: flex; align-items: center; }
.df-search input { width: 100%; padding: 7px 28px 7px 10px; font-size: 13px; border: 1px solid var(--line); border-radius: 8px; outline: none; }
.df-search input:focus { border-color: var(--primary); box-shadow: 0 0 0 3px rgba(79,70,229,.1); }
.df-clear { position: absolute; right: 6px; border: 0; background: transparent; color: var(--muted); font-size: 17px; line-height: 1; cursor: pointer; padding: 2px 4px; }
.df-clear:hover { color: var(--text); }
.df-status { padding: 7px 8px; font-size: 13px; border: 1px solid var(--line); border-radius: 8px; background: #fff; color: var(--text); }
.df-count { margin-left: auto; }
</style>
