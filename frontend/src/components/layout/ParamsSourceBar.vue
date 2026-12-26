<template>
  <!-- 本次生效参数提示条：一行看全「这次跑用的是哪些值、分别来自哪里」，点开看逐项来源 -->
  <div class="ps-bar" :class="{ open }">
    <button class="ps-line" type="button" :aria-expanded="open" title="点开查看每项参数的来源" @click="open = !open">
      <SlidersHorizontal :size="13" class="ps-ic" />
      <span class="ps-title">本次生效参数</span>
      <span class="ps-summary">{{ summary }}</span>
      <ChevronDown :size="14" class="ps-chev" />
    </button>
    <div v-if="open" class="ps-detail">
      <div v-for="it in items" :key="it.label" class="ps-row">
        <span class="ps-k">{{ it.label }}</span>
        <span class="ps-v">{{ it.value }}</span>
        <span class="ps-src" :class="it.source">{{ sourceLabel(it.source) }}</span>
      </div>
      <div class="ps-note">优先级：本页表单 &gt; 库级 &gt; 个人设置 &gt; 系统参数（管理员全局）&gt; .env 默认；在本页表单里改过的项以表单为准（标记为「本页调整」）。</div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { SlidersHorizontal, ChevronDown } from 'lucide-vue-next'

const props = defineProps({
  // [{ label:'Top-K', value:'5', source:'form' | 'kb' | 'personal' | 'system' }]
  items: { type: Array, default: () => [] },
})

const open = ref(false)
const summary = computed(() => props.items.map((i) => `${i.label} ${i.value}`).join(' · '))

const SOURCE_TEXT = { form: '本页调整', kb: '库级', personal: '个人设置', sysconfig: '系统参数', system: '系统默认' }
function sourceLabel(s) {
  return SOURCE_TEXT[s] || s || ''
}
</script>

<style scoped>
.ps-bar {
  margin: 10px 0; border: 1px solid var(--line-soft); border-radius: 9px;
  background: #f8f9fe; font-size: 12px; color: var(--text-2);
}
.ps-line {
  display: flex; align-items: center; gap: 7px; width: 100%;
  padding: 7px 10px; border: 0; background: transparent; cursor: pointer;
  font-size: 12px; color: inherit; text-align: left; line-height: 1.5;
}
.ps-line:hover { color: var(--text); }
.ps-ic { color: var(--primary); flex-shrink: 0; }
.ps-title { font-weight: 600; color: var(--text); flex-shrink: 0; }
.ps-summary { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ps-chev { flex-shrink: 0; color: var(--muted); transition: transform .18s; }
.ps-bar.open .ps-chev { transform: rotate(180deg); }
.ps-detail { padding: 2px 10px 10px; border-top: 1px dashed var(--line); }
.ps-row { display: flex; align-items: center; gap: 8px; padding: 4px 0; }
.ps-k { width: 96px; flex-shrink: 0; color: var(--muted); }
.ps-v { flex: 1; min-width: 0; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ps-src { flex-shrink: 0; font-size: 11px; padding: 1px 7px; border-radius: 9px; background: #eef0f6; color: #5b6478; }
.ps-src.form { background: #e8f0ff; color: #2b62c9; }
.ps-src.kb { background: #ece7ff; color: #6b45c8; }
.ps-src.personal { background: #e6f7ee; color: #14875a; }
.ps-src.system { background: #f0f1f5; color: #6b7385; }
.ps-src.sysconfig { background: #f3efff; color: #5b3fc4; }
.ps-note { margin-top: 6px; color: var(--muted); font-size: 11px; line-height: 1.5; }
</style>
