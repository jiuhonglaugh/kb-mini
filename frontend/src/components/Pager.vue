<template>
  <div class="pager" v-if="total > 0">
    <span class="pager-info">共 {{ total }} 条 · 第 {{ page }}/{{ totalPages }} 页</span>
    <select v-model="pageSizeLocal" class="pager-size" @change="onSize">
      <option v-for="s in sizes" :key="s" :value="s">{{ s }} 条/页</option>
    </select>
    <div class="pager-btns">
      <button class="pager-btn" :disabled="page <= 1" @click="go(1)" title="首页">«</button>
      <button class="pager-btn" :disabled="page <= 1" @click="go(page - 1)" title="上一页">‹</button>
      <template v-for="(p, i) in pageList" :key="i">
        <span v-if="p === '…'" class="pager-ellipsis">…</span>
        <button
          v-else
          class="pager-btn"
          :class="{ cur: p === page }"
          @click="go(p)"
        >{{ p }}</button>
      </template>
      <button class="pager-btn" :disabled="page >= totalPages" @click="go(page + 1)" title="下一页">›</button>
      <button class="pager-btn" :disabled="page >= totalPages" @click="go(totalPages)" title="末页">»</button>
    </div>
    <span class="pager-jump">
      跳至
      <input v-model.number="jumpTo" type="number" min="1" :max="totalPages" @keyup.enter="doJump" />
      页
      <button class="pager-btn" @click="doJump">GO</button>
    </span>
  </div>
</template>

<script setup>
import { ref, computed, watch } from 'vue'

const props = defineProps({
  total: { type: Number, default: 0 },
  page: { type: Number, default: 1 },
  pageSize: { type: Number, default: 5 },
  sizes: { type: Array, default: () => [5, 10, 20, 50] },
})
const emit = defineEmits(['update:page', 'update:pageSize', 'change'])

const pageSizeLocal = ref(props.pageSize)
const jumpTo = ref(props.page)
watch(() => props.pageSize, v => { pageSizeLocal.value = v })
watch(() => props.page, v => { jumpTo.value = v })

const totalPages = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)))
const pageList = computed(() => {
  const t = totalPages.value
  const cur = props.page
  const span = 2
  const set = new Set([1, t])
  for (let p = cur - span; p <= cur + span; p++) if (p >= 1 && p <= t) set.add(p)
  const list = [...set].sort((a, b) => a - b)
  const out = []
  for (let i = 0; i < list.length; i++) {
    if (i > 0 && list[i] - list[i - 1] > 1) out.push('…')
    out.push(list[i])
  }
  return out
})

function go(p) {
  const target = Math.min(Math.max(1, p), totalPages.value)
  if (target !== props.page) {
    emit('update:page', target)
    emit('change', target, props.pageSize)
  }
}
function onSize() {
  emit('update:pageSize', pageSizeLocal.value)
  emit('update:page', 1)
  emit('change', 1, pageSizeLocal.value)
}
function doJump() {
  const p = Number(jumpTo.value)
  if (!isNaN(p) && p >= 1) go(p)
}
</script>

<style scoped>
.pager { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--line-soft); }
.pager-info { color: var(--muted); font-size: 12px; }
.pager-size { width: auto; padding: 5px 8px; font-size: 12px; }
.pager-btns { display: flex; gap: 4px; }
.pager-btn { min-width: 30px; padding: 4px 8px; font-size: 12px; }
.pager-btn.cur { background: var(--primary); color: #fff; border-color: transparent; }
.pager-jump { display: flex; align-items: center; gap: 5px; color: var(--muted); font-size: 12px; }
.pager-jump input { width: 54px; padding: 4px 6px; font-size: 12px; }
.pager-btn:disabled { opacity: .4; }
.pager-btn.cur:hover { background: var(--primary); color: #fff; }
</style>
