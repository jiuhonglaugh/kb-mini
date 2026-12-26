<template>
  <!-- 空间范围选择器：所有使用空间维度的页面共用一份状态（见 composables/useScope.js） -->
  <div v-if="show" ref="root" class="scope-switch" :class="{ compact, open }" :title="tip">
    <button
      type="button"
      class="ss-btn"
      :aria-expanded="open"
      aria-haspopup="listbox"
      @click="toggle"
    >
      <Globe :size="compact ? 13 : 15" class="ss-ic" />
      <span class="ss-label">{{ currentLabel }}</span>
      <ChevronDown :size="14" class="ss-caret" :class="{ rot: open }" />
    </button>
    <Teleport to="body">
      <transition name="ss-pop">
        <div v-if="open" class="ss-menu" :style="menuStyle" role="listbox">
          <div class="ss-menu-head">切换数据空间</div>
          <button
            v-for="s in scopeState.items"
            :key="s.scope"
            type="button"
            class="ss-opt"
            :class="{ on: s.scope === scopeState.scope }"
            role="option"
            :aria-selected="s.scope === scopeState.scope"
            @click="pick(s.scope)"
          >
            <span class="ss-opt-label">{{ s.label }}</span>
            <Check v-if="s.scope === scopeState.scope" :size="14" class="ss-check" />
          </button>
        </div>
      </transition>
    </Teleport>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { Globe, ChevronDown, Check } from 'lucide-vue-next'
import { scopeState, setScope } from '../../composables/useScope'

const props = defineProps({
  // compact：用于筛选工具条里（更紧凑的高度）；默认用于页面标题右侧
  compact: { type: Boolean, default: false },
})

// 只有一个可选空间时没必要出现下拉，直接隐藏
const show = computed(() => scopeState.ready && scopeState.items.length > 1)
const currentLabel = computed(() => {
  const cur = scopeState.items.find((s) => s.scope === scopeState.scope)
  return cur ? cur.label : '个人空间'
})
const tip = computed(() => `当前数据空间：${currentLabel.value}（各页面共用，可切换）`)

const root = ref(null)
const open = ref(false)
const pos = ref({ left: 0, top: 0, width: 0 })
const menuStyle = computed(() => ({
  left: pos.value.left + 'px',
  top: pos.value.top + 'px',
  minWidth: Math.max(pos.value.width, 172) + 'px',
}))

function place() {
  const el = root.value
  if (!el) return
  const r = el.getBoundingClientRect()
  const width = Math.max(r.width, 172)
  // 右侧超出视口时向左收，避免菜单被截断
  const left = Math.min(Math.max(8, r.left), Math.max(8, window.innerWidth - width - 8))
  pos.value = { left, top: r.bottom + 6, width: r.width }
}

function openMenu() {
  place()
  open.value = true
  nextTick(() => {
    window.addEventListener('scroll', onViewportChange, true)
    window.addEventListener('resize', onViewportChange)
    document.addEventListener('mousedown', onDocDown, true)
    document.addEventListener('keydown', onKey)
  })
}

function closeMenu() {
  if (!open.value) return
  open.value = false
  window.removeEventListener('scroll', onViewportChange, true)
  window.removeEventListener('resize', onViewportChange)
  document.removeEventListener('mousedown', onDocDown, true)
  document.removeEventListener('keydown', onKey)
}

function toggle() {
  open.value ? closeMenu() : openMenu()
}
function onViewportChange() { place() }
function onDocDown(e) {
  const t = e.target
  if (root.value && root.value.contains(t)) return
  if (t && t.closest && t.closest('.ss-menu')) return
  closeMenu()
}
function onKey(e) {
  if (e.key === 'Escape') closeMenu()
}
function pick(value) {
  setScope(value)
  closeMenu()
}

watch(() => scopeState.items.length, () => { if (!show.value) closeMenu() })
onBeforeUnmount(closeMenu)
</script>

<style scoped>
.scope-switch { position: relative; display: inline-flex; align-items: center; max-width: 220px; }
.ss-btn {
  display: inline-flex; align-items: center; gap: 6px;
  height: 36px; padding: 0 9px 0 11px; max-width: 220px;
  border: 1px solid var(--line); border-radius: 10px; background: #fff;
  color: var(--text); font-size: 13px; font-weight: 500; line-height: 1;
  cursor: pointer; transition: border-color .15s, box-shadow .15s, background .15s;
}
.ss-btn:hover { border-color: #c9cdf0; background: #fafbff; }
.scope-switch.open .ss-btn,
.ss-btn:focus-visible { outline: none; border-color: var(--primary); box-shadow: 0 0 0 3px rgba(79,70,229,.12); }
.ss-ic {
  color: var(--primary); flex-shrink: 0;
  width: 24px; height: 24px; padding: 5px; border-radius: 7px;
  background: var(--primary-soft, #eef0ff);
}
.ss-label { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ss-caret { color: var(--muted); flex-shrink: 0; transition: transform .18s; }
.ss-caret.rot { transform: rotate(180deg); color: var(--primary); }

.scope-switch.compact .ss-btn { height: 32px; padding: 0 8px 0 9px; font-size: 12.5px; border-radius: 9px; }
.scope-switch.compact .ss-ic { width: 21px; height: 21px; padding: 4px; border-radius: 6px; }

/* 菜单挂到 body：不受父级 overflow / 定位影响，避免错位 */
.ss-menu {
  position: fixed; z-index: 3000;
  padding: 6px; background: #fff; border: 1px solid var(--line);
  border-radius: 12px; box-shadow: 0 12px 32px rgba(31,35,68,.16), 0 2px 6px rgba(31,35,68,.06);
  max-height: 300px; overflow-y: auto;
}
.ss-menu-head { padding: 5px 8px 6px; font-size: 11px; color: var(--muted); letter-spacing: .3px; }
.ss-opt {
  display: flex; align-items: center; gap: 8px; width: 100%;
  padding: 8px 10px; border: 0; border-radius: 8px; background: transparent;
  color: var(--text); font-size: 13px; text-align: left; cursor: pointer; line-height: 1.2;
  transition: background .12s, color .12s;
}
.ss-opt:hover { background: #f4f5fb; }
.ss-opt.on { background: var(--primary-soft, #eef0ff); color: var(--primary); font-weight: 650; }
.ss-opt-label { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ss-check { flex-shrink: 0; color: var(--primary); }

.ss-pop-enter-active, .ss-pop-leave-active { transition: opacity .12s, transform .12s; }
.ss-pop-enter-from, .ss-pop-leave-to { opacity: 0; transform: translateY(-4px); }

@media (max-width: 720px) {
  .scope-switch, .ss-btn { max-width: 150px; }
  .ss-label { max-width: 84px; }
}
</style>
