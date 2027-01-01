<template>
  <div class="src-preview" :class="{ fill: fillHeight }">
    <div class="src-head">
      <div>
        <b>📄 {{ source?.filename || doc.filename }}</b>
        <div class="hint" v-if="source">
          {{ kindLabel }} · {{ source.char_count }} 字符 · 共 {{ source.total_lines }} 行
        </div>
      </div>
      <div v-if="showDownload" class="row" style="gap:8px">
        <a v-if="canDownload" class="btn-link" :href="downloadUrl" target="_blank" rel="noopener">⬇ 下载原件</a>
        <span v-else class="btn-link disabled" aria-disabled="true" title="无下载权限，当前仅可查看，无法下载原件">⬇ 下载原件</span>
      </div>
    </div>

    <div v-if="loading" class="empty" style="padding:30px">加载源文档…</div>
    <div v-else-if="error" class="empty" style="padding:30px;color:#c0392b">{{ error }}</div>
    <div v-else-if="snapshot" class="snapshot-box">
      <div class="snapshot-note">⚠ 原文档已被删除或更新，无法再打开原文；以下为当时保存的命中片段快照。</div>
      <div class="snapshot-meta">
        <b>{{ doc.filename }}</b>
        <span v-if="focus?.heading_path">🧭 {{ focus.heading_path }}</span>
        <span v-if="focus?.page">第 {{ focus.page }} 页</span>
      </div>
      <pre class="snapshot-text">{{ snapshot }}</pre>
    </div>
    <template v-else-if="source">
      <!-- 定位信息条 -->
      <div v-if="focus && focus.active" class="focus-bar">
        <span class="tag blue">定位</span>
        <span v-if="focus.page" class="muted">第 {{ focus.page }} 页</span>
        <span v-if="focus.heading_path" class="muted">🧭 {{ focus.heading_path }}</span>
        <span class="muted" v-else-if="focus.char_start >= 0">字符 {{ focus.char_start }}–{{ focus.char_end }}</span>
      </div>

      <!-- 视图切换：仅 PDF 有原版渲染 -->
      <div v-if="kind === 'pdf'" class="view-tabs">
        <button :class="{ on: viewMode === 'render' }" @click="viewMode = 'render'">原版渲染</button>
        <button :class="{ on: viewMode === 'text' }" @click="viewMode = 'text'">解析文本</button>
      </div>

      <!-- PDF 原版 -->
      <iframe
        v-if="kind === 'pdf' && viewMode === 'render'"
        class="pdf-frame"
        :src="pdfSrc"
        title="PDF 预览"
      ></iframe>

      <!-- 文本视图：markdown 渲染 HTML / 其他显示纯文本 + 高亮 -->
      <div v-show="!(kind === 'pdf' && viewMode === 'render')" class="text-view" ref="textView">
        <!-- Markdown：定位时用纯文本+高亮保证可见，否则渲染 HTML -->
        <template v-if="kind === 'markdown'">
          <pre v-if="hasHighlight"><span>{{ beforeText }}</span><mark ref="markEl">{{ hitText }}</mark><span>{{ afterText }}</span></pre>
          <div v-else class="md-body" v-html="source.html"></div>
        </template>
        <!-- 其他：纯文本 + 字符区间高亮 -->
        <pre v-else-if="!hasHighlight">{{ source.text }}</pre>
        <pre v-else><span>{{ beforeText }}</span><mark ref="markEl">{{ hitText }}</mark><span>{{ afterText }}</span></pre>
      </div>

      <!-- 分页控件（大文件） -->
      <div v-if="source.total_pages > 1" class="pager-row">
        <button :disabled="source.page <= 1" @click="goto(source.page - 1)">‹ 上一页</button>
        <span class="muted">第 {{ source.page }} / {{ source.total_pages }} 页</span>
        <button :disabled="source.page >= source.total_pages" @click="goto(source.page + 1)">下一页 ›</button>
      </div>
      <p v-if="focus && focus.active && focus.char_start < 0" class="hint">该切块无可定位字符区间，点文档行「重建」后重新入库即可定位。</p>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import { get } from '../api'

const props = defineProps({
  doc: { type: Object, required: true },
  focus: { type: Object, default: null }, // {char_start,char_end,page,heading_path,content,active}
  pageSize: { type: Number, default: 200 }, // 每页行数
  fillHeight: { type: Boolean, default: false }, // 撑满父容器高度（等高布局用）
  canDownload: { type: Boolean, default: true }, // 是否允许下载原件（只读/无下载权限时为 false）
  showDownload: { type: Boolean, default: true }, // 是否显示下载入口（如定位弹窗里不显示）
})

const source = ref(null)
const loading = ref(true)
const error = ref('')
// 原文档已删除/重建时的兜底：展示历史记录里保存的片段正文快照
const snapshot = ref('')
const failedDoc = ref(null)
const viewMode = ref('text')
const markEl = ref(null)
const textView = ref(null)
// 说明：fill 模式完全交给 CSS flex 完成（.src-preview.fill .text-view { flex:1; min-height:0 }），
// 不再用 JS 测量像素高度。JS 测量会与内容加载/布局重排发生竞态，导致 txt 预览高度不稳定。

const downloadUrl = computed(() => `/api/documents/${props.doc.id}/download`)
const kind = computed(() => source.value?.kind || 'text')
const kindLabel = computed(() => ({
  pdf: 'PDF 文档', docx: 'Word 文档', markdown: 'Markdown', text: '文本',
}[kind.value] || '文档'))

const pdfSrc = computed(() => {
  const base = source.value?.file_url || `/api/documents/${props.doc.id}/file`
  const page = props.focus?.active && props.focus.page ? props.focus.page : 1
  return `${base}#page=${page}`
})

// 当前页内高亮：把全局字符区间换算到本页文本
const pageCharStart = computed(() => source.value?.char_start ?? 0)
const hasHighlight = computed(() =>
  props.focus?.active && props.focus.char_start >= 0 && props.focus.char_end > props.focus.char_start
  && props.focus.char_end >= pageCharStart.value
)
const beforeText = computed(() => {
  if (!hasHighlight.value) return ''
  const s = Math.max(0, props.focus.char_start - pageCharStart.value)
  return source.value.text.slice(0, s)
})
const hitText = computed(() => {
  if (!hasHighlight.value) return ''
  const s = Math.max(0, props.focus.char_start - pageCharStart.value)
  const e = Math.min(source.value.text.length, props.focus.char_end - pageCharStart.value)
  return source.value.text.slice(s, e)
})
const afterText = computed(() => {
  if (!hasHighlight.value) return ''
  const e = Math.min(source.value.text.length, props.focus.char_end - pageCharStart.value)
  return source.value.text.slice(e)
})

let loadSeq = 0 // 竞态保护：只保留最后一次加载结果
const focusChar = () => (props.focus?.active && props.focus.char_start >= 0 ? props.focus.char_start : -1)

async function load(page = 1, locateChar = -1) {
  const seq = ++loadSeq
  loading.value = true
  error.value = ''
  snapshot.value = ''
  failedDoc.value = null
  try {
    const params = { page, page_size: props.pageSize }
    if (locateChar >= 0) params.locate_char = locateChar
    const data = await get(`/api/documents/${props.doc.id}/source`, { params })
    if (seq !== loadSeq) return  // 已有更新的请求，丢弃本结果
    source.value = data
    viewMode.value = data.kind === 'pdf' && props.focus?.page ? 'render' : 'text'
    await scrollToFocus()
  } catch (e) {
    if (seq !== loadSeq) return
    if (e?.status === 404 && props.focus?.content) {
      // 文档已被删除或重建：用当时的命中片段快照代替报错
      snapshot.value = props.focus.content
      failedDoc.value = props.doc?.id ?? null
    } else {
      error.value = e.message || '加载失败'
    }
  } finally {
    if (seq === loadSeq) loading.value = false
  }
}

function goto(page) { load(page, -1) }

async function scrollToFocus() {
  await nextTick()
  if (markEl.value && typeof markEl.value.scrollIntoView === 'function') {
    markEl.value.scrollIntoView({ block: 'center', behavior: 'smooth' })
  }
}

// doc 变化：若已有激活定位则按定位字符加载（含组件首次挂载），否则第一页
watch(() => props.doc?.id, () => load(1, focusChar()), { immediate: true })
// focus 变化：按定位字符跳到对应页并高亮
watch(() => props.focus, (f) => {
  if (!f?.active) return
  // 文档已不存在（走快照兜底）时，切换片段直接换用对应快照正文
  if (failedDoc.value && failedDoc.value === props.doc?.id) {
    if (f.content) snapshot.value = f.content
    return
  }
  if (!source.value) return
  if (source.value.kind === 'pdf') { viewMode.value = 'render'; return }
  if (f.char_start >= 0) load(1, f.char_start)
}, { deep: true })
</script>

<style scoped>
.src-preview { margin-top: 8px; }
.src-preview.fill { margin-top: 0; flex: 1; min-height: 0; display: flex; flex-direction: column; }
.src-preview.fill .src-head, .src-preview.fill .focus-bar, .src-preview.fill .view-tabs, .src-preview.fill .pager-row { flex-shrink: 0; }
/* fill 模式：文本区用 flex:1 撑满剩余高度，与内容格式（md/txt/docx）无关，首屏即稳定。 */
.src-preview.fill .text-view { flex: 1 1 auto; min-height: 0; height: auto; max-height: none; }
.src-preview.fill .pdf-frame { flex: 1; min-height: 0; height: auto; }
.src-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 12px; }
.btn-link { color: var(--primary); font-size: 13px; font-weight: 600; text-decoration: none; cursor: pointer; padding: 6px 10px; border: 1px solid var(--line); border-radius: 8px; }
.btn-link:hover { background: var(--primary-soft); text-decoration: none; }
.btn-link.disabled { color: var(--muted); background: var(--line-soft); border-color: var(--line); border-style: dashed; cursor: not-allowed; }
.btn-link.disabled:hover { background: var(--line-soft); }
.focus-bar { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; padding: 8px 12px; background: var(--primary-soft); border-radius: 8px; margin-bottom: 10px; }
.tag.blue { background: #e3ecff; color: #2c5cc5; }
.view-tabs { display: flex; gap: 6px; margin-bottom: 10px; }
.view-tabs button.on { background: var(--primary); color: #fff; border-color: var(--primary); }
.pdf-frame { width: 100%; height: 620px; border: 1px solid var(--line); border-radius: 10px; }
.text-view { max-height: 620px; overflow: auto; padding: 14px; border: 1px solid var(--line); border-radius: 8px; background: #fcfcfe; }
/* 关键：内层 <pre> 必须清掉全局 pre 的 max-height/border/background/padding，
   否则 txt 会被限制在 280px 形成"下方留白"，而 md 用的是 <div> 不受影响。 */
.text-view > pre {
  margin: 0; white-space: pre-wrap; word-break: break-word; font-size: 12.5px; line-height: 1.7;
  max-height: none; border: 0; border-radius: 0; background: transparent; padding: 0; overflow: visible;
}
.text-view mark { background: #ffe08a; color: #6b4b00; padding: 1px 2px; border-radius: 3px; box-shadow: 0 0 0 2px rgba(255,196,0,.35); animation: flash-hit 1.6s ease 2; }
@keyframes flash-hit { 0%,100% { background: #ffe08a; } 50% { background: #ffb52e; box-shadow: 0 0 0 5px rgba(255,181,46,.45); } }
.md-body { font-size: 13.5px; line-height: 1.75; color: var(--text); }
.md-body :deep(h1), .md-body :deep(h2), .md-body :deep(h3) { margin: 14px 0 8px; line-height: 1.3; }
.md-body :deep(h1) { font-size: 22px; }
.md-body :deep(h2) { font-size: 18px; }
.md-body :deep(h3) { font-size: 15px; }
.md-body :deep(code) { background: var(--line-soft); padding: 1px 5px; border-radius: 4px; font-size: 12px; }
.md-body :deep(pre) { background: #1e2233; color: #e6e9f5; padding: 12px; border-radius: 8px; overflow: auto; }
.md-body :deep(pre code) { background: transparent; padding: 0; color: inherit; }
.md-body :deep(table) { border-collapse: collapse; margin: 10px 0; }
.md-body :deep(th), .md-body :deep(td) { border: 1px solid var(--line); padding: 6px 10px; }
.md-body :deep(blockquote) { border-left: 3px solid var(--primary-2); padding-left: 12px; color: var(--muted); margin: 10px 0; }
.md-body :deep(a) { color: var(--primary); }
/* docx 内嵌图片（后端解析出的 Markdown 图片）：按预览区宽度自适应 */
.md-body :deep(img.md-img), .md-body :deep(img) {
  display: block; max-width: 100%; height: auto; margin: 10px 0;
  border: 1px solid var(--line); border-radius: 8px; background: #fff;
  box-shadow: 0 2px 10px rgba(30, 40, 80, .06);
}
.pager-row { display: flex; align-items: center; justify-content: center; gap: 14px; margin-top: 12px; }

.snapshot-box { border: 1px solid #fde3a7; background: #fffbf2; border-radius: 10px; padding: 12px 14px; }
.snapshot-note { font-size: 12.5px; color: #9a6200; margin-bottom: 8px; line-height: 1.5; }
.snapshot-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; font-size: 12px; color: var(--text-2); margin-bottom: 8px; }
.snapshot-text { white-space: pre-wrap; word-break: break-word; font-size: 13px; line-height: 1.75; margin: 0; padding: 10px 12px; border-radius: 8px; background: #fff; border: 1px solid var(--line); max-height: 420px; overflow: auto; }
</style>
