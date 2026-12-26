<template>
  <div class="tn">
    <div class="tn-row" @click="toggle" :title="node.name">
      <input v-if="checkable" type="checkbox" class="tn-check" :checked="checked"
             :indeterminate="indeterminate" @click.stop="onCheck" />
      <span class="tn-caret" :class="{ open: open }" v-if="isDir">
        <svg viewBox="0 0 16 16" width="12" height="12"><path d="M6 4l4 4-4 4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>
      </span>
      <span class="tn-caret placeholder" v-else></span>
      <span class="tn-ic" v-if="isDir">
        <svg viewBox="0 0 16 16" width="14" height="14"><path d="M2 4.5h4l1.2 1.5H14v6.5H2z" fill="currentColor" opacity=".85"/></svg>
      </span>
      <span class="tn-ic doc" v-else>
        <svg viewBox="0 0 16 16" width="14" height="14"><path d="M4 2h5l3 3v9H4z" fill="none" stroke="currentColor" stroke-width="1.3"/><path d="M9 2v3h3" fill="none" stroke="currentColor" stroke-width="1.3"/></svg>
      </span>
      <span class="tn-name">{{ node.name }}</span>
      <span class="tn-meta" v-if="node.type === 'kb'">{{ node.count }} 篇</span>
      <span class="tn-meta" v-else-if="node.type === 'doc' && node.count">{{ node.count }} 块</span>
      <span class="tn-meta" v-else-if="node.type === 'file' && node.size">{{ fmtSize(node.size) }}</span>
    </div>
    <div class="tn-children" v-if="isDir && open">
      <TreeNode v-for="(c, i) in node.children" :key="i" :node="c" :depth="depth + 1" />
    </div>
  </div>
</template>

<script setup>
import { ref, computed, inject } from 'vue'
const props = defineProps({ node: { type: Object, required: true }, depth: { type: Number, default: 0 } })
const isDir = computed(() => props.node.type === 'dir' || props.node.type === 'kb')
// 所有目录/知识库节点默认折叠，只展示顶层名称，点箭头再展开子项
const open = ref(false)

// 勾选状态由父组件通过 provide 注入（递归组件避免层层传参）：
// sel = { has(key), toggle(node, checked), someChildren(node) }
const sel = inject('treeSelection', null)
const checkable = computed(() => !!sel)
const keyOf = (n) => n.key

// 收集节点及全部后代的 key
function allKeys(n) {
  const out = [keyOf(n)]
  for (const c of n.children || []) out.push(...allKeys(c))
  return out
}
const checked = computed(() => sel ? sel.has(keyOf(props.node)) : false)
const indeterminate = computed(() => {
  if (!sel || !isDir.value || !props.node.children?.length) return false
  return checked.value ? false : sel.someChildren(props.node) > 0
})
function toggle() { if (isDir.value) open.value = !open.value }
function onCheck() {
  if (!sel) return
  const next = !checked.value
  sel.toggle(props.node, next, allKeys(props.node))
}
function fmtSize(n) {
  if (!n) return ''
  if (n < 1024) return n + ' B'
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' K'
  return (n / 1024 / 1024).toFixed(1) + ' M'
}
</script>

<style scoped>
.tn { font-size: 12px; }
.tn-row { display: flex; align-items: center; gap: 5px; padding: 4px 6px; border-radius: 5px; cursor: default; color: var(--text); }
.tn-row:hover { background: var(--line-soft); }
.tn-check { width: 13px; height: 13px; margin: 0 2px 0 0; accent-color: var(--primary); cursor: pointer; flex: none; }
.tn-caret { width: 12px; display: inline-flex; flex: none; color: var(--muted); cursor: pointer; transition: transform .12s; }
.tn-caret.open { transform: rotate(90deg); }
.tn-caret.placeholder { cursor: default; }
.tn-ic { display: inline-flex; color: var(--primary); flex: none; }
.tn-ic.doc { color: var(--muted); }
.tn-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tn-meta { color: var(--muted); font-size: 10.5px; flex: none; }
.tn-children { margin-left: 14px; padding-left: 8px; border-left: 1px solid var(--line); }
</style>
