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
      <p v-if="locateFailed" class="hint">未能定位到原文中的对应片段：该切块没有可用的字符位置，且原文里也没检索到它的正文（原文可能已更新）。可在文档行点「重建」后重试。</p>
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

// 当前页内高亮：把全文坐标的定位区间换算到本页文本。
// 本次实际定位区间优先后端解析结果（source.locate）：入库区间缺失/过期时后端会按片段正文重新检索定位；
// 后端未给出时回退到调用方传入的 focus 区间。
const pageCharStart = computed(() => source.value?.char_start ?? 0)
const locRange = computed(() => {
  const l = source.value?.locate
  if (l && l.start >= 0 && l.end > l.start) return { start: l.start, end: l.end }
  const f = props.focus
  if (f?.active && f.char_start >= 0 && f.char_end > f.char_start) return { start: f.char_start, end: f.char_end }
  return null
})
const hasHighlight = computed(() =>
  props.focus?.active && !!locRange.value && locRange.value.end >= pageCharStart.value
)
// 定位失败提示：请求了定位但没能在原文里定到区间（PDF 原版按页渲染时不算失败）
const locateFailed = computed(() => {
  const f = props.focus
  if (!f?.active || !source.value) return false
  if (kind.value === 'pdf' && f.page) return false
  return !hasHighlight.value
})
const beforeText = computed(() => {
  if (!hasHighlight.value) return ''
  const s = Math.max(0, locRange.value.start - pageCharStart.value)
  return source.value.text.slice(0, s)
})
const hitText = computed(() => {
  if (!hasHighlight.value) return ''
  const s = Math.max(0, locRange.value.start - pageCharStart.value)
  const e = Math.min(source.value.text.length, locRange.value.end - pageCharStart.value)
  return source.value.text.slice(s, e)
})
const afterText = computed(() => {
  if (!hasHighlight.value) return ''
  const e = Math.min(source.value.text.length, locRange.value.end - pageCharStart.value)
  return source.value.text.slice(e)
})

let loadSeq = 0 // 竞态保护：只保留最后一次加载结果
// 定位请求参数：char_start/char_end 是入库时记录的区间，content 兜底按正文重新检索原文位置
function locateParams() {
  const f = props.focus
  const p = {}
  if (!f?.active) return p
  if (f.char_start >= 0) {
    p.locate_char = f.char_start
    if (f.char_end > f.char_start) p.locate_end = f.char_end
  }
  if (f.content) p.locate_text = String(f.content).slice(0, 800)
  return p
}

async function load(page = 1, locate = false) {
  const seq = ++loadSeq
  loading.value = true
  error.value = ''
  snapshot.value = ''
  failedDoc.value = null
  try {
    const params = { page, page_size: props.pageSize }
    if (locate) Object.assign(params, locateParams())
    const data = await get(`/api/documents/${props.doc.id}/source`, { params })
    if (seq !== loadSeq) return  // 已有更新的请求，丢弃本结果
    source.value = data
    viewMode.value = data.kind === 'pdf' && props.focus?.page ? 'render' : 'text'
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
  // 必须等 loading 复位的这次渲染完成后再滚动：loading 期间 .text-view 还没进 DOM，
  // 原来在 try 里紧接着滚动时 markEl 为空，滚不到高亮处（表现为高亮了但看不到、像没定位到）。
  if (seq === loadSeq) await scrollToFocus()
}

function goto(page) { load(page, false) }

async function scrollToFocus() {
  // 等 DOM 更新 + 两帧渲染：<mark> 挂载、字体与布局稳定之后再算位置，避免用旧坐标滚动
  await nextTick()
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))
  // 极端情况下高亮节点还没渲染出来（如紧接着又有一次重绘），短暂重试几次
  for (let i = 0; i < 6 && !markEl.value; i++) {
    await new Promise((r) => setTimeout(r, 60))
  }
  const el = markEl.value
  if (!el || typeof el.scrollIntoView !== 'function') return
  // 用瞬时跳转（不做平滑动画）：平滑滚动在嵌套滚动容器里容易被后续重绘/布局变化打断，
  // 表现为「高亮已经出现但停在文档顶部没滚过去」。瞬时跳转结果确定，也符合「点了就到位」的直觉。
  el.scrollIntoView({ block: 'center', behavior: 'auto' })
  // 兜底校验：若外层滚动容器（.text-view / .modal）仍有偏移导致高亮不在可视区，手动补滚一次
  await new Promise((r) => requestAnimationFrame(r))
  const r = el.getBoundingClientRect()
  const vh = window.innerHeight
  const tv = textView.value
  const box = tv ? tv.getBoundingClientRect() : { top: 0, bottom: vh }
  const visible = r.bottom > Math.max(box.top, 0) && r.top < Math.min(box.bottom, vh)
  if (!visible) {
    if (tv && tv.scrollHeight > tv.clientHeight) {
      const top = r.top - tv.getBoundingClientRect().top + tv.scrollTop
      tv.scrollTop = Math.max(0, Math.round(top - tv.clientHeight / 2 + el.offsetHeight / 2))
    }
    el.scrollIntoView({ block: 'center', behavior: 'auto' })
  }
}

// doc 变化：若已有激活定位则按定位加载（含组件首次挂载），否则第一页
watch(() => props.doc?.id, () => load(1, true), { immediate: true })
// focus 变化：按定位区间定位并高亮（没有入库区间时也会带正文去后端重新检索位置）
watch(() => props.focus, (f) => {
  if (!f?.active) return
  // 文档已不存在（走快照兜底）时，切换片段直接换用对应快照正文
  if (failedDoc.value && failedDoc.value === props.doc?.id) {
    if (f.content) snapshot.value = f.content
    return
  }
  if (!source.value) return
  if (source.value.kind === 'pdf') { viewMode.value = 'render'; return }
  load(1, true)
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
/* 全局 reset（* { margin:0; padding:0 }）把 p / ul / ol 的间距和缩进都清掉了：
   ul/ol 没有 padding-left 时，列表符号会画到内容区左侧外面，被 .text-view 的边框裁掉半截。
   这里为 Markdown 渲染出的块级元素恢复基础排版。 */
.md-body :deep(p) { margin: 8px 0; }
.md-body :deep(ul), .md-body :deep(ol) { margin: 8px 0; padding-left: 1.8em; }
.md-body :deep(li) { margin: 3px 0; }
.md-body :deep(li > ul), .md-body :deep(li > ol) { margin: 2px 0; }
.md-body :deep(hr) { border: 0; border-top: 1px solid var(--line); margin: 14px 0; }
.md-body :deep(h1), .md-body :deep(h2), .md-body :deep(h3) { margin: 14px 0 8px; line-height: 1.3; }
.md-body :deep(h1) { font-size: 22px; }
.md-body :deep(h2) { font-size: 18px; }
.md-body :deep(h3) { font-size: 15px; }
.md-body :deep(h4), .md-body :deep(h5), .md-body :deep(h6) { margin: 12px 0 6px; line-height: 1.35; font-size: 14px; }
.md-body :deep(h1):first-child, .md-body :deep(h2):first-child, .md-body :deep(h3):first-child,
.md-body :deep(p):first-child, .md-body :deep(ul):first-child, .md-body :deep(ol):first-child { margin-top: 0; }
.md-body :deep(code) { background: var(--line-soft); padding: 1px 5px; border-radius: 4px; font-size: 12px; }
.md-body :deep(pre) { background: #1e2233; color: #e6e9f5; padding: 12px; border: 0; border-radius: 8px; overflow: auto; }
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
