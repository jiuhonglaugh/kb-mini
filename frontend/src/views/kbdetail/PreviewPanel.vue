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
            <p class="hint">共 {{ chunksTotal }} 块，当前第 {{ chunkPage }} 页（每页 {{ chunkPageSize }} 条） · 点击切块可展开 / 收起全文</p>
            <div
              v-for="c in chunks"
              :key="c.id"
              class="chunk-item"
              :class="{ open: expanded.has(c.id) }"
            >
              <div class="row">
                <b>#{{ c.chunk_index }}</b>
                <span v-if="c.heading_path" class="tag blue">{{ c.heading_path }}</span>
                <span v-if="c.page" class="tag">第{{ c.page }}页</span>
              </div>
              <div class="chunk-body">
                <template v-if="!expanded.has(c.id)">
                  <pre class="chunk-text" @click="toggle(c.id)">{{ c.content || '（无内容）' }}</pre>
                </template>
                <template v-else>
                  <textarea
                    v-if="editing.has(c.id)"
                    v-auto-height
                    v-model="c.content"
                    class="chunk-textarea"
                    :readonly="!docCan(findDoc(activeDocId), 'can_edit')"
                    @input="fitHeight($event.target)"
                  ></textarea>
                  <pre v-else class="chunk-text full" @click="toggle(c.id)">{{ c.content || '（无内容）' }}</pre>
                  <div class="chunk-actions-row">
                    <button @click.stop="locateChunk(c)" title="定位到原文">📍定位</button>
                    <button
                      v-if="docCan(findDoc(activeDocId), 'can_edit')"
                      @click.stop="toggleEdit(c.id)"
                      :title="editing.has(c.id) ? '退出编辑' : '编辑切块内容'"
                    >{{ editing.has(c.id) ? '✏️完成编辑' : '✏️编辑' }}</button>
                    <button
                      v-if="editing.has(c.id) && docCan(findDoc(activeDocId), 'can_edit')"
                      @click.stop="saveChunk(c)"
                      title="保存修改"
                    >💾保存</button>
                  </div>
                </template>
                <button class="chunk-toggle" @click="toggle(c.id)">
                  {{ expanded.has(c.id) ? '收起 ▴' : '展开全文 ▾' }}
                </button>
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
import { ref, watch, nextTick } from 'vue'
import Pager from '../../components/Pager.vue'
import SourcePreview from '../../components/SourcePreview.vue'
import { useKb } from './context'

const {
  previewType, clearPreview, chunksTotal, chunkPage, chunkPageSize, currentDoc, chunks, loadChunks,
  docCan, findDoc, activeDocId, locateChunk, saveChunk, sourceDoc, sourceFocus, previewPageSize,
} = useKb()

// 与审计日志召回片段一致：点击切块正文展开 / 收起全文；换文档或翻页时全部收起
const expanded = ref(new Set())
const editing = ref(new Set())
watch(chunks, () => {
  expanded.value = new Set()
  editing.value = new Set()
})

function toggle(id) {
  const next = new Set(expanded.value)
  if (next.has(id)) {
    next.delete(id)
    const ed = new Set(editing.value)
    ed.delete(id)
    editing.value = ed
  } else {
    next.add(id)
  }
  expanded.value = next
}
function toggleEdit(id) {
  const next = new Set(editing.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  editing.value = next
}

// 编辑框高度随全文自适应，不出现内部滚动条
// v-model 赋值与自定义指令 mounted 的先后顺序不保证，需等文本写入 DOM 后再测量
function fitHeight(el) {
  if (!el) return
  el.style.height = 'auto'
  el.style.height = Math.max(el.scrollHeight, 120) + 'px'
}
const vAutoHeight = {
  mounted(el) {
    nextTick(() => fitHeight(el))
    requestAnimationFrame(() => fitHeight(el))
  },
  updated(el) {
    nextTick(() => fitHeight(el))
  },
}
</script>

<style scoped>
.col-right { min-width: 0; min-height: 0; display: flex; flex-direction: column; }
.col-right > .card { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; }
.preview-card { min-height: 0; }
.section-title { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
.section-title h3 { font-size: 16px; }
.tag.blue { background: #e3ecff; color: #2c5cc5; }
/* 切块卡片：与审计日志召回片段一致的展开 / 收起交互 */
.chunk-item {
  margin-top: 10px; background: #fff; border: 1px solid var(--line); border-radius: 13px;
  padding: 12px 14px; display: flex; flex-direction: column; gap: 9px;
  box-shadow: 0 2px 10px rgba(30, 40, 80, .04);
  transition: border-color .15s, box-shadow .15s;
}
.chunk-item:hover { border-color: #c9c3f5; box-shadow: 0 6px 20px rgba(60, 60, 140, .08); }
.chunk-item.open { border-color: #c9c3f5; }
.chunk-body { cursor: default; }
.chunk-text {
  margin: 0; padding: 10px 12px;
  background: #fafbff; border: 1px solid var(--line-soft); border-radius: 9px;
  font-family: inherit; font-size: 12.5px; line-height: 1.75; color: var(--text);
  white-space: pre-wrap; word-break: break-word;
  display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 3; overflow: hidden;
  user-select: text; cursor: pointer;
}
/* 展开态：与审计日志召回片段一致，不截断、不限制高度 */
.chunk-text.full { display: block; -webkit-line-clamp: unset; overflow: visible; max-height: none; }
.chunk-textarea {
  display: block; width: 100%; box-sizing: border-box;
  padding: 10px 12px; margin: 0 !important;
  background: #fafbff; border: 1px solid var(--line); border-radius: 9px;
  font-family: inherit; font-size: 12.5px; line-height: 1.75; color: var(--text);
  resize: none; overflow: hidden; cursor: text;
}
.chunk-toggle {
  margin-top: 4px; border: none; background: transparent; color: var(--primary);
  font-size: 11.5px; font-weight: 600; cursor: pointer; padding: 2px 4px; border-radius: 6px;
}
.chunk-toggle:hover { background: var(--primary-soft); }
.chunk-actions-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; cursor: default; }
.chunk-actions-row button {
  border: 1px solid var(--line); background: #fff; color: var(--text-2);
  font-size: 12px; border-radius: 7px; padding: 4px 10px; cursor: pointer; transition: all .15s;
}
.chunk-actions-row button:hover { color: var(--primary); border-color: var(--primary); background: var(--primary-soft); }
@media (max-width: 1100px) {
  .col-right { position: static; }
}
</style>
