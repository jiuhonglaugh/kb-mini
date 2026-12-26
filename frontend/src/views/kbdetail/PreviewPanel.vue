<template>
      <div class="col-right">
        <div class="card preview-card">
          <div class="section-title">
            <h3>🖥 预览区</h3>
            <button v-if="previewType" class="secondary" @click="clearPreview">关闭</button>
          </div>

          <div v-if="!previewType" class="empty" style="padding:50px 20px">
            <div class="emoji">👀</div>
            点击左侧「预览」或「切块」，结果将在这里显示
          </div>

          <!-- 切块预览 -->
          <template v-else-if="previewType === 'chunks'">
            <h4>🧩 切块预览 · {{ currentDoc }}</h4>
            <p class="hint">共 {{ chunksTotal }} 块，当前第 {{ chunkPage }} 页（每页 {{ chunkPageSize }} 条）</p>
            <div v-for="c in chunks" :key="c.id" class="chunk-item">
              <div class="row">
                <b>#{{ c.chunk_index }}</b>
                <span v-if="c.heading_path" class="tag blue">{{ c.heading_path }}</span>
                <span v-if="c.page" class="tag">第{{ c.page }}页</span>
              </div>
              <div class="chunk-edit-row">
                <textarea v-model="c.content" rows="6" :readonly="!docCan(findDoc(activeDocId), 'can_edit')"></textarea>
                <div class="chunk-actions">
                  <button @click="locateChunk(c)" title="定位到原文">📍定位</button>
                  <button v-if="docCan(findDoc(activeDocId), 'can_edit')" @click="saveChunk(c)" title="保存修改">💾保存</button>
                </div>
              </div>
            </div>
            <div v-if="!chunks.length" class="empty" style="padding:24px">该文档暂无切块</div>
            <p class="hint">修改后会重新向量化该切块。</p>
            <Pager :total="chunksTotal" v-model:page="chunkPage" v-model:page-size="chunkPageSize" @change="loadChunks" />
          </template>

          <!-- 源文档预览 -->
          <template v-else-if="previewType === 'source'">
            <SourcePreview :doc="sourceDoc" :focus="sourceFocus" :page-size="previewPageSize" fill-height :can-download="sourceDoc ? docCan(sourceDoc, 'can_download') : false" />
          </template>
        </div>
      </div>
</template>

<script setup>
import Pager from '../../components/Pager.vue'
import SourcePreview from '../../components/SourcePreview.vue'
import { useKb } from './context'

const {
  previewType, clearPreview, chunksTotal, chunkPage, chunkPageSize, currentDoc, chunks, loadChunks,
  docCan, findDoc, activeDocId, locateChunk, saveChunk, sourceDoc, sourceFocus, previewPageSize,
} = useKb()
</script>

<style scoped>
.col-right { min-width: 0; min-height: 0; display: flex; flex-direction: column; }
.col-right > .card { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; }
.preview-card { min-height: 0; }
.section-title { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
.section-title h3 { font-size: 16px; }
.tag.blue { background: #e3ecff; color: #2c5cc5; }
.chunk-item { margin-top: 12px; }
.chunk-edit-row { display: flex; align-items: stretch; gap: 8px; margin-top: 8px; }
.chunk-edit-row textarea { flex: 1; min-width: 0; margin-top: 0 !important; }
.chunk-actions { display: flex; flex-direction: column; justify-content: center; gap: 8px; flex-shrink: 0; }
.chunk-actions button {
  writing-mode: vertical-rl; text-orientation: upright;
  width: 34px; padding: 10px 6px; line-height: 1.2;
  font-size: 13px; letter-spacing: 2px; white-space: nowrap;
}
@media (max-width: 1100px) {
  .col-right { position: static; }
}
</style>
