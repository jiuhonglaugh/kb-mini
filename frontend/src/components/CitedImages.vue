<template>
  <div v-if="pics.length" class="cited-imgs">
    <div class="cited-head">
      🖼 本答案引用的图片（{{ pics.length }} 张）
      <span class="cited-tip">点击缩略图查看原图</span>
    </div>
    <div class="cited-list">
      <figure v-for="p in pics" :key="p.doc_id + '|' + p.img_key" class="cited-item">
        <ChunkImage :doc-id="p.doc_id" :img-key="p.img_key" :alt="`${p.filename} · ${p.fig}`" />
        <figcaption :title="`${p.filename} · ${p.fig}`">
          <b>[{{ p.ref }}]</b> {{ p.filename }} · {{ p.fig }}
        </figcaption>
      </figure>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import ChunkImage from './ChunkImage.vue'

/**
 * 答案引用图片：把本次引用里「图片块」（带 img_key）的条目列成缩略图墙，[n] 与答案里的引用编号一致。
 * 同一张图（同 doc_id + img_key）只展示一次。
 * 传入 answer（答案原文）时只列答案正文实际引用到的编号（[1]、[2][3]、[1-3] 都能识别）；
 * 答案没写任何引用标记（模型没标 [n]）时退回展示全部召回命中的图片块。
 */
const props = defineProps({
  items: { type: Array, default: () => [] },
  answer: { type: String, default: '' },
})

function citedRefs(text) {
  const set = new Set()
  const re = /\[(\d+)(?:\s*[-~–—]\s*(\d+))?\]/g
  let m
  while ((m = re.exec(String(text || '')))) {
    const a = Number(m[1])
    const b = m[2] ? Number(m[2]) : a
    if (!a || b < a) continue
    for (let n = a; n <= Math.min(b, a + 30); n++) set.add(n)
  }
  return set
}

function figLabel(content) {
  const m = /^\[(图\d+)\s*图片文字/.exec(String(content || ''))
  return m ? m[1] : '图片'
}

const pics = computed(() => {
  const seen = new Set()
  const out = []
  const refs = props.answer ? citedRefs(props.answer) : new Set()
  ;(props.items || []).forEach((it, idx) => {
    if (!it || !it.img_key) return
    if (refs.size && !refs.has(idx + 1)) return
    const key = `${it.doc_id}|${it.img_key}`
    if (seen.has(key)) return
    seen.add(key)
    out.push({
      ref: idx + 1, doc_id: it.doc_id, img_key: it.img_key,
      filename: it.filename || '未知文档', fig: figLabel(it.content),
    })
  })
  return out
})
</script>

<style scoped>
.cited-imgs { margin-top: 14px; padding-top: 12px; border-top: 1px dashed var(--line-soft); }
.cited-head { display: flex; align-items: center; gap: 8px; font-size: 12.5px; font-weight: 600; color: var(--text); }
.cited-tip { font-weight: 400; font-size: 11.5px; color: var(--muted); }
.cited-list { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 8px; }
.cited-item { margin: 0; flex: 0 1 220px; min-width: 140px; max-width: 240px; }
.cited-item :deep(.ci-wrap) { margin-top: 0; }
.cited-item :deep(.ci-thumb) { display: block; width: 100%; }
.cited-item :deep(.ci-thumb img) { max-height: 140px; width: 100%; object-fit: contain; }
.cited-item figcaption { margin-top: 4px; font-size: 11.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cited-item figcaption b { color: var(--primary); font-weight: 600; }
</style>
