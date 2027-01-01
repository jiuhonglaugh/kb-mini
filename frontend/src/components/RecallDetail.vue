<template>
  <Teleport to="body">
    <div class="rd-mask" @click.self="$emit('close')">
      <div class="rd-modal" role="dialog" aria-modal="true">
        <div class="rd-head">
          <div class="rd-title">
            <span class="rd-rank">#{{ rank }}</span>
            <h3>召回片段详情</h3>
            <span v-if="item.kb_name" class="tag kb-tag">{{ item.kb_name }}</span>
            <span v-if="isReranked" class="tag rr">已重排</span>
            <span v-else class="tag plain">未重排</span>
          </div>
          <button class="ghost rd-close" @click="$emit('close')"><X :size="15" /> 关闭</button>
        </div>

        <div class="rd-source">
          <FileText :size="14" class="rd-src-ic" />
          <b :title="item.filename">{{ item.filename || '未知文档' }}</b>
          <span class="muted">· 第 {{ (item.chunk_index ?? 0) + 1 }} 块</span>
          <span v-if="item.chunk_id != null" class="muted">· chunk #{{ item.chunk_id }}</span>
          <span v-if="item.page" class="muted">· 第 {{ item.page }} 页</span>
          <span v-if="item.heading_path" class="muted rd-heading" :title="item.heading_path">· {{ item.heading_path }}</span>
        </div>

        <div class="rd-scores" :class="{ reranked: isReranked }">
          <template v-if="isReranked">
            <div class="rd-score before">
              <div class="sc-label">重排前 · 粗排分</div>
              <div class="sc-val">{{ fmt(item.recall_score) }}</div>
              <div class="sc-sub">
                向量 / 融合召回分
                <template v-if="item.recall_rank"> · 粗排第 {{ item.recall_rank }} 名</template>
              </div>
            </div>
            <div class="rd-arrow">→</div>
            <div class="rd-score after">
              <div class="sc-label">重排后 · 精排分</div>
              <div class="sc-val">{{ fmt(item.score) }}</div>
              <div class="sc-sub">
                归一化精排分（排序与低分线口径）
                <template v-if="item.rerank_rank"> · 第 {{ item.rerank_rank }} 名</template>
              </div>
            </div>
            <div class="rd-score raw">
              <div class="sc-label">重排原始分</div>
              <div class="sc-val">{{ fmt(item.rerank_score) }}</div>
              <div class="sc-sub">重排模型原始输出</div>
            </div>
          </template>
          <template v-else>
            <div class="rd-score plain">
              <div class="sc-label">召回分（本次未重排）</div>
              <div class="sc-val">{{ fmt(item.score) }}</div>
              <div class="sc-sub">
                向量 / 融合召回分
                <template v-if="item.recall_rank"> · 粗排第 {{ item.recall_rank }} 名</template>
              </div>
            </div>
          </template>
        </div>

        <div v-if="rankDeltaText" class="rd-delta" :class="deltaClass">{{ rankDeltaText }}</div>
        <div v-if="metaNote" class="rd-meta" :class="meta && meta.applied ? 'ok' : 'warn'">{{ metaNote }}</div>

        <ChunkImage v-if="item.img_key" :doc-id="item.doc_id" :img-key="item.img_key"
                    :alt="`${item.filename || '文档'} · 第 ${(item.chunk_index ?? 0) + 1} 块（图片块）`" />
        <div class="rd-section-title">
          <span>{{ item.img_key ? '识别文字（整图已还原）' : '召回片段全文' }}</span>
          <button class="ghost rd-copy" @click="copyContent"><Copy :size="13" /> {{ copied ? '已复制' : '复制片段' }}</button>
        </div>
        <pre class="rd-content">{{ item.content || '（无内容）' }}</pre>

        <div class="rd-foot">
          <button v-if="locatable && item.doc_id" class="ghost" @click="$emit('locate', item)"><MapPin :size="14" /> 定位原文</button>
          <div class="spacer"></div>
          <button class="primary" @click="$emit('close')">关闭</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { X, FileText, Copy, MapPin } from 'lucide-vue-next'
import { toast } from '../api'
import ChunkImage from './ChunkImage.vue'
import { score } from '../utils/format'

const fmt = (v) => score(v, 4)

const props = defineProps({
  item: { type: Object, required: true },
  rank: { type: Number, default: 1 },
  rerank: { type: Boolean, default: false },
  meta: { type: Object, default: null },
  // 仅接入了原文定位能力的页面（历史记录 / 测试问答）才显示「定位原文」按钮
  locatable: { type: Boolean, default: false },
})
const emit = defineEmits(['close', 'locate'])

const copied = ref(false)
let copyTimer = null
const isReranked = computed(() => !!props.rerank)


const rankDeltaText = computed(() => {
  const a = Number(props.item.recall_rank || 0)
  const b = Number(props.item.rerank_rank || 0)
  if (!a || !b) return ''
  const d = a - b
  if (d > 0) return `↑ 重排后上升 ${d} 名（粗排第 ${a} 名 → 精排第 ${b} 名）`
  if (d < 0) return `↓ 重排后下降 ${-d} 名（粗排第 ${a} 名 → 精排第 ${b} 名）`
  return `排名不变（粗排第 ${a} 名 → 精排第 ${b} 名）`
})
const deltaClass = computed(() => {
  const a = Number(props.item.recall_rank || 0)
  const b = Number(props.item.rerank_rank || 0)
  if (!a || !b) return ''
  return a > b ? 'up' : a < b ? 'down' : 'same'
})

function fallbackLabel(reason) {
  if (!reason) return '重排序接口调用失败'
  if (reason === 'circuit_open') return '重排序接口连续失败已熔断，稍后自动恢复'
  return reason
}

const metaNote = computed(() => {
  const m = props.meta
  if (!m || !m.enabled) return ''
  if (m.applied) {
    const model = m.model ? `（${m.model}）` : ''
    return `✨ 本次共召回 ${m.candidates} 条候选，经 ${m.profile_name || '重排序接口'}${model} 精排后展示当前结果，耗时 ${m.elapsed_ms}ms`
  }
  if (m.fallback_reason) {
    return `⚠ 已配置重排序但本次未生效：${fallbackLabel(m.fallback_reason)}，当前为粗排原始分数与顺序`
  }
  return ''
})

async function copyContent() {
  const text = props.item.content || ''
  if (!text) return
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text)
    } else {
      const ta = document.createElement('textarea')
      ta.value = text
      ta.style.position = 'fixed'
      ta.style.opacity = '0'
      document.body.appendChild(ta)
      ta.select()
      document.execCommand('copy')
      document.body.removeChild(ta)
    }
    copied.value = true
    toast('片段已复制', 'success')
    clearTimeout(copyTimer)
    copyTimer = setTimeout(() => { copied.value = false }, 1500)
  } catch {
    toast('复制失败，请手动选中文字复制', 'error')
  }
}

function onKey(e) {
  if (e.key === 'Escape') emit('close')
}
watch(() => props.item, () => {
  copied.value = false
  clearTimeout(copyTimer)
})

onMounted(() => {
  window.addEventListener('keydown', onKey)
  // 打开弹层时锁住底层滚动
  document.body.style.overflow = 'hidden'
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey)
  document.body.style.overflow = ''
  clearTimeout(copyTimer)
})
</script>

<style scoped>
.rd-mask {
  position: fixed; inset: 0; z-index: 800;
  background: rgba(20, 22, 35, .5);
  display: flex; align-items: center; justify-content: center;
  padding: 20px;
}
.rd-modal {
  width: min(820px, 96vw); max-height: 90vh;
  display: flex; flex-direction: column; gap: 12px;
  background: #fff; border-radius: 16px;
  box-shadow: 0 18px 60px rgba(20, 30, 60, .28);
  padding: 20px 22px;
  overflow: hidden;
}
.rd-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-shrink: 0; }
.rd-title { display: flex; align-items: center; gap: 8px; min-width: 0; flex-wrap: wrap; }
.rd-title h3 { margin: 0; font-size: 16px; }
.rd-rank { font-weight: 800; color: var(--primary); font-variant-numeric: tabular-nums; }
.rd-close { flex-shrink: 0; }
.kb-tag { background: #f0eaff; color: #7048c8; }
.tag.rr { background: #e0f5f0; color: #0e7a5f; }
.tag.plain { background: #f2f3f8; color: #6b7390; }
.rd-source {
  display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
  font-size: 12.5px; color: var(--text-2);
  padding: 8px 11px; background: var(--line-soft); border-radius: 9px;
  flex-shrink: 0;
}
.rd-source b { color: var(--text); max-width: 100%; overflow-wrap: anywhere; }
.rd-src-ic { color: var(--primary); flex-shrink: 0; }
.rd-heading { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 320px; }
.rd-scores { display: flex; align-items: stretch; gap: 10px; flex-shrink: 0; flex-wrap: wrap; }
.rd-score {
  flex: 1 1 150px; min-width: 140px;
  border: 1px solid var(--line); border-radius: 11px; padding: 10px 12px;
  display: flex; flex-direction: column; gap: 3px;
}
.rd-score.before { background: #f7f8fc; }
.rd-score.after { background: #eefbf6; border-color: #b8ecd8; }
.rd-score.raw { background: #f5f7ff; }
.rd-score.plain { background: #f7f8fc; }
.sc-label { font-size: 11.5px; color: var(--text-2); font-weight: 600; }
.sc-val { font-size: 22px; font-weight: 800; color: var(--primary); font-variant-numeric: tabular-nums; line-height: 1.25; }
.rd-score.after .sc-val { color: #0e7a5f; }
.sc-sub { font-size: 11px; color: var(--muted); line-height: 1.45; }
.rd-arrow { display: flex; align-items: center; color: var(--muted); font-size: 18px; font-weight: 700; flex-shrink: 0; }
.rd-delta {
  font-size: 12px; padding: 6px 10px; border-radius: 8px; flex-shrink: 0; width: fit-content;
  background: var(--line-soft); color: var(--text-2);
}
.rd-delta.up { background: #e9f9f0; color: #0b7a4b; }
.rd-delta.down { background: #fff1f0; color: #c0392b; }
.rd-meta { font-size: 12px; line-height: 1.55; padding: 8px 11px; border-radius: 9px; flex-shrink: 0; }
.rd-meta.ok { background: #eefbf6; border: 1px solid #b8ecd8; color: #0e7a5f; }
.rd-meta.warn { background: #fff7e6; border: 1px solid #ffd591; color: #a86a00; }
.rd-section-title {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  font-size: 13px; font-weight: 700; color: var(--text-2); flex-shrink: 0; margin-top: 2px;
}
.rd-copy { padding: 4px 10px; font-size: 12px; display: inline-flex; align-items: center; gap: 4px; }
.rd-content {
  margin: 0; padding: 13px 14px;
  background: #fafbff; border: 1px solid var(--line); border-radius: 10px;
  white-space: pre-wrap; word-break: break-word;
  font-family: inherit; font-size: 13px; line-height: 1.75; color: var(--text);
  overflow-y: auto; flex: 1; min-height: 90px; max-height: 46vh;
  user-select: text;
}
.rd-foot { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.rd-foot button { display: inline-flex; align-items: center; gap: 5px; }
@media (max-width: 640px) {
  .rd-modal { padding: 16px; max-height: 94vh; }
  .rd-arrow { display: none; }
  .rd-score { flex: 1 1 100%; }
  .rd-heading { max-width: 100%; }
}
</style>
