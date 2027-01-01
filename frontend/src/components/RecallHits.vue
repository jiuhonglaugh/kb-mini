<template>
  <div class="rh-list" :class="{ dense }">
    <article
      v-for="(it, i) in items"
      :key="(it.chunk_id ?? i) + '-' + i"
      class="rh-item"
      :class="{ open: expanded.has(i), low: isLow(it), clickable, relevant: !!it.relevant }"
      @click="onCardClick(it, i)"
    >
      <div class="rh-head">
        <span class="rh-rank" :class="'r' + Math.min(i + 1, 4)">{{ i + 1 }}</span>
        <div class="rh-title">
          <div class="rh-name">
            <span v-if="it.kb_name" class="rh-kb">{{ it.kb_name }}</span>
            <b :title="it.filename">{{ it.filename || '未知文档' }}</b>
            <span v-if="it.relevant" class="rh-tag ok">期望命中</span>
            <span v-if="it.img_key" class="rh-tag img" title="命中的是文档内嵌图片（检索图内文字小块，返回整图文字）">🖼 图片块</span>
            <span v-if="it.matched_query" class="rh-tag rw" :title="'由改写查询召回：' + it.matched_query">改写命中</span>
          </div>
          <div class="rh-sub">
            第 {{ (it.chunk_index ?? 0) + 1 }} 块
            <template v-if="it.page"> · 第 {{ it.page }} 页</template>
            <template v-if="it.heading_path"> · <span class="rh-heading" :title="it.heading_path">{{ it.heading_path }}</span></template>
            <span v-if="isLow(it)" class="rh-tag low">低于参考线</span>
          </div>
        </div>
        <button v-if="detailButton" class="rh-detail" @click.stop="$emit('select', it, i)">🧾 详情</button>
      </div>

      <div class="rh-scores">
        <template v-if="reranked">
          <div class="sc-box after">
            <span class="sc-k">精排分</span>
            <b class="sc-v">{{ fmt(it.score) }}</b>
            <span v-if="it.rerank_rank" class="sc-r">第 {{ it.rerank_rank }} 名</span>
          </div>
          <div class="sc-box before">
            <span class="sc-k">粗排分</span>
            <b class="sc-v">{{ fmt(it.recall_score) }}</b>
            <span v-if="it.recall_rank" class="sc-r">第 {{ it.recall_rank }} 名</span>
          </div>
          <div class="sc-box raw">
            <span class="sc-k">重排原始分</span>
            <b class="sc-v">{{ fmt(it.rerank_score) }}</b>
          </div>
          <span v-if="deltaText(it)" class="rh-delta" :class="deltaClass(it)">{{ deltaText(it) }}</span>
        </template>
        <template v-else>
          <div class="sc-box plain">
            <span class="sc-k">召回分</span>
            <b class="sc-v">{{ fmt(it.score) }}</b>
            <span v-if="it.recall_rank" class="sc-r">第 {{ it.recall_rank }} 名</span>
          </div>
        </template>
      </div>

      <ChunkImage v-if="it.img_key" :doc-id="it.doc_id" :img-key="it.img_key"
                  :alt="`${it.filename || '文档'} · 第${(it.chunk_index ?? 0) + 1}块（图片块）`" />
      <div class="rh-body" @click="toggle(i)">
        <pre class="rh-text">{{ it.content || '（无内容）' }}</pre>
        <button class="rh-toggle" @click.stop="toggle(i)">
          {{ expanded.has(i) ? '收起 ▴' : '展开全文 ▾' }}
        </button>
      </div>
    </article>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import ChunkImage from './ChunkImage.vue'

/**
 * 召回片段列表（统一渲染：审计抽屉、评测「片段对比」共用）
 *
 * - reranked=true 时按「精排分 / 粗排分 / 重排原始分 + 名次变化」展示双轨分数，
 *   否则只展示召回分；具体分数字段来自后端召回结果 / 审计快照（字段同构）。
 * - lowLine > 0 时低于该线的片段加「低于参考线」标记。
 * - 点击「详情」或卡片（clickable）触发 select(item, index)，由父级打开 RecallDetail。
 */
const props = defineProps({
  items: { type: Array, default: () => [] },
  reranked: { type: Boolean, default: false },
  lowLine: { type: Number, default: 0 },
  dense: { type: Boolean, default: false },
  clickable: { type: Boolean, default: false },
  detailButton: { type: Boolean, default: true },
})
const emit = defineEmits(['select'])

const expanded = ref(new Set())

// 换一批结果时收起全部
watch(() => props.items, () => { expanded.value = new Set() })

const fmt = (v) => {
  if (v === null || v === undefined || v === '') return '—'
  const n = Number(v)
  return Number.isFinite(n) ? n.toFixed(3) : '—'
}

function isLow(it) {
  const s = Number(it?.score ?? 0)
  return props.lowLine > 0 && s > 0 && s < Number(props.lowLine)
}

function deltaText(it) {
  const a = Number(it?.recall_rank || 0)
  const b = Number(it?.rerank_rank || 0)
  if (!a || !b) return ''
  const d = a - b
  if (d > 0) return `↑ 上升 ${d} 名`
  if (d < 0) return `↓ 下降 ${-d} 名`
  return '名次不变'
}
function deltaClass(it) {
  const a = Number(it?.recall_rank || 0)
  const b = Number(it?.rerank_rank || 0)
  return a > b ? 'up' : a < b ? 'down' : 'same'
}

function toggle(i) {
  const next = new Set(expanded.value)
  if (next.has(i)) next.delete(i)
  else next.add(i)
  expanded.value = next
}

function onCardClick(it, i) {
  if (!props.clickable) return
  emit('select', it, i)
}
</script>

<style scoped>
.rh-list { display: flex; flex-direction: column; gap: 10px; }
.rh-item {
  background: #fff; border: 1px solid var(--line); border-radius: 13px;
  padding: 12px 14px; display: flex; flex-direction: column; gap: 9px;
  box-shadow: 0 2px 10px rgba(30, 40, 80, .04);
  transition: border-color .15s, box-shadow .15s;
}
.rh-item:hover { border-color: #c9c3f5; box-shadow: 0 6px 20px rgba(60, 60, 140, .08); }
.rh-item.clickable { cursor: pointer; }
.rh-item.low { border-left: 3px solid #f0b24a; }
.rh-item.relevant { border-left: 3px solid var(--ok, #1a8a55); }

.rh-head { display: flex; align-items: flex-start; gap: 10px; min-width: 0; }
.rh-rank {
  width: 26px; height: 26px; border-radius: 8px; flex-shrink: 0;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 800; font-variant-numeric: tabular-nums;
  background: #eef0f6; color: #6b7390;
}
.rh-rank.r1 { background: linear-gradient(135deg, #7c6cf0, #9d8bf7); color: #fff; }
.rh-rank.r2 { background: #e5e0ff; color: #5b45c7; }
.rh-rank.r3 { background: #ece9ff; color: #6b53c9; }
.rh-title { min-width: 0; display: flex; flex-direction: column; gap: 3px; flex: 1; }
.rh-name { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 13.5px; color: var(--text); min-width: 0; }
.rh-name b { overflow-wrap: anywhere; }
.rh-kb { font-size: 10.5px; font-weight: 700; color: #7048c8; background: #f0eaff; border-radius: 6px; padding: 1px 6px; white-space: nowrap; }
.rh-sub { font-size: 11.5px; color: var(--muted); display: flex; align-items: center; gap: 4px; flex-wrap: wrap; }
.rh-heading { max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rh-tag { font-size: 10px; font-weight: 700; border-radius: 6px; padding: 1px 6px; white-space: nowrap; }
.rh-tag.low { color: #b26b00; background: #fff1d6; }
.rh-tag.ok { color: #1a8a55; background: #e6f7ee; }
.rh-tag.rw { color: #7e22ce; background: #f3e8ff; }
.rh-tag.img { color: #1d6fb8; background: #e8f4ff; }
.rh-detail {
  flex-shrink: 0; border: 1px solid var(--line); background: #fff; color: var(--text-2);
  font-size: 12px; border-radius: 7px; padding: 3px 9px; cursor: pointer; transition: all .15s;
}
.rh-detail:hover { color: var(--primary); border-color: var(--primary); background: var(--primary-soft); }

.rh-scores { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.sc-box { display: inline-flex; align-items: baseline; gap: 5px; border-radius: 8px; padding: 4px 9px; font-size: 11px; }
.sc-box .sc-k { color: var(--text-2); font-weight: 600; }
.sc-box .sc-v { font-size: 14px; font-weight: 800; font-variant-numeric: tabular-nums; }
.sc-box .sc-r { color: var(--muted); font-size: 10.5px; }
.sc-box.after { background: #eefbf6; border: 1px solid #b8ecd8; }
.sc-box.after .sc-v { color: #0e7a5f; }
.sc-box.before { background: #f5f6fb; border: 1px solid var(--line); }
.sc-box.raw { background: #f5f7ff; border: 1px solid #e0e5ff; }
.sc-box.plain { background: #f5f6fb; border: 1px solid var(--line); }
.sc-box.plain .sc-v { color: var(--primary); }
.rh-delta { font-size: 10.5px; font-weight: 700; border-radius: 7px; padding: 2px 7px; }
.rh-delta.up { background: #e9f9f0; color: #0b7a4b; }
.rh-delta.down { background: #fff1f0; color: #c0392b; }
.rh-delta.same { background: #eef0f6; color: #6b7390; }

.rh-body { position: relative; cursor: pointer; }
.rh-text {
  margin: 0; padding: 10px 12px;
  background: #fafbff; border: 1px solid var(--line-soft); border-radius: 9px;
  font-family: inherit; font-size: 12.5px; line-height: 1.75; color: var(--text);
  white-space: pre-wrap; word-break: break-word;
  display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 3; overflow: hidden;
  user-select: text;
}
.rh-item.open .rh-text { display: block; -webkit-line-clamp: unset; overflow: visible; max-height: none; }
.rh-toggle {
  margin-top: 4px; border: none; background: transparent; color: var(--primary);
  font-size: 11.5px; font-weight: 600; cursor: pointer; padding: 2px 4px; border-radius: 6px;
}
.rh-toggle:hover { background: var(--primary-soft); }

/* 紧凑模式（评测「片段对比」两框并列时用） */
.dense { gap: 6px; }
.dense .rh-item { padding: 8px 10px; gap: 6px; border-radius: 9px; box-shadow: none; }
.dense .rh-rankspace, .dense .rh-rank { width: 22px; height: 22px; font-size: 11px; border-radius: 6px; }
.dense .rh-name { font-size: 12.5px; }
.dense .rh-text { font-size: 12px; padding: 7px 9px; -webkit-line-clamp: 2; }
.dense .rh-scores { gap: 5px; }
.dense .sc-box { padding: 2px 7px; }
.dense .sc-box .sc-v { font-size: 12.5px; }
</style>
