<template>
  <div class="drp" ref="root">
    <button class="drp-trigger" :class="{ active: !!displayText }" @click="toggle">
      <span class="drp-ico">◷</span>
      <span class="drp-text">{{ displayText || '选择时间范围（精确到秒）' }}</span>
      <span class="drp-caret">▾</span>
    </button>

    <div v-if="open" class="drp-panel">
      <div class="drp-body">
        <div class="drp-shortcuts">
          <div class="drp-sh-title">快捷选择</div>
          <button
            v-for="s in shortcuts"
            :key="s.key"
            :class="{ cur: activeShortcut === s.key }"
            @click="applyShortcut(s.key)"
          >{{ s.label }}</button>
        </div>
        <div class="drp-cal-area">
          <div class="drp-nav">
            <button class="drp-navbtn" @click="prevYear" title="上一年">«</button>
            <button class="drp-navbtn" @click="prevMonth" title="上一月">‹</button>
            <span class="drp-nav-title">{{ leftYear }} 年 {{ leftMonth + 1 }} 月</span>
            <span class="drp-nav-gap"></span>
            <span class="drp-nav-title">{{ rightYear }} 年 {{ rightMonth + 1 }} 月</span>
            <button class="drp-navbtn" @click="nextMonth" title="下一月">›</button>
            <button class="drp-navbtn" @click="nextYear" title="下一年">»</button>
          </div>
          <div class="drp-months">
            <div class="drp-month" v-for="(cells, mi) in [leftCells, rightCells]" :key="mi">
              <div class="drp-week"><span v-for="w in weeks" :key="w">{{ w }}</span></div>
              <div class="drp-grid">
                <template v-for="(c, i) in cells" :key="i">
                  <span v-if="c.blank" class="drp-cell blank"></span>
                  <span v-else class="drp-cell" :class="cellClass(c)" @click="pick(c)">{{ c.d }}</span>
                </template>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="drp-foot">
        <div class="drp-timefield">
          <label>开始时间</label>
          <input type="time" step="1" v-model="tempStartTime" />
        </div>
        <span class="drp-tilde">~</span>
        <div class="drp-timefield">
          <label>结束时间</label>
          <input type="time" step="1" v-model="tempEndTime" />
        </div>
        <span class="drp-foot-sep"></span>
        <button class="drp-btn ghost" @click="clearAll">清除</button>
        <button class="drp-btn primary" @click="confirm">确定</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'

const props = defineProps({
  // { start: 'YYYY-MM-DD HH:mm:ss', end: 'YYYY-MM-DD HH:mm:ss' }
  modelValue: { type: Object, default: () => ({ start: '', end: '' }) },
})
const emit = defineEmits(['update:modelValue'])

const root = ref(null)
const open = ref(false)
const weeks = ['一', '二', '三', '四', '五', '六', '日']
const shortcuts = [
  { key: 'today', label: '今天' },
  { key: 'yesterday', label: '昨天' },
  { key: '7d', label: '近 7 天' },
  { key: '30d', label: '近 30 天' },
  { key: 'thisMonth', label: '本月' },
  { key: 'lastMonth', label: '上月' },
  { key: 'custom', label: '自定义' },
]
const activeShortcut = ref('')

const now = new Date()
const leftYear = ref(now.getFullYear())
const leftMonth = ref(now.getMonth())
const rightYear = computed(() => (leftMonth.value === 11 ? leftYear.value + 1 : leftYear.value))
const rightMonth = computed(() => (leftMonth.value + 1) % 12)

const tempStart = ref('')
const tempEnd = ref('')
const tempStartTime = ref('00:00:00')
const tempEndTime = ref('23:59:59')

function pad(n) { return String(n).padStart(2, '0') }
function fmt(y, m, d) { return `${y}-${pad(m + 1)}-${pad(d)}` }
function parseDateStr(s) {
  if (!s) return null
  const m = String(s).match(/^(\d{4})-(\d{2})-(\d{2})/)
  return m ? { y: +m[1], m: +m[2] - 1, d: +m[3] } : null
}
function todayStr() {
  const t = new Date()
  return fmt(t.getFullYear(), t.getMonth(), t.getDate())
}
function shiftDay(base, delta) {
  const d = new Date(base.getFullYear(), base.getMonth(), base.getDate() + delta)
  return fmt(d.getFullYear(), d.getMonth(), d.getDate())
}
function monthCells(year, month) {
  const lead = (new Date(year, month, 1).getDay() + 6) % 7
  const days = new Date(year, month + 1, 0).getDate()
  const cells = []
  for (let i = 0; i < lead; i++) cells.push({ blank: true })
  for (let d = 1; d <= days; d++) cells.push({ blank: false, d, key: fmt(year, month, d) })
  return cells
}
const leftCells = computed(() => monthCells(leftYear.value, leftMonth.value))
const rightCells = computed(() => monthCells(rightYear.value, rightMonth.value))

const displayText = computed(() => {
  const s = props.modelValue?.start, e = props.modelValue?.end
  if (!s && !e) return ''
  return `${s || '…'}  ~  ${e || '…'}`
})

function cellClass(c) {
  const out = []
  if (c.key === tempStart.value) out.push('start')
  if (c.key === tempEnd.value) out.push('end')
  if (tempStart.value && tempEnd.value && c.key > tempStart.value && c.key < tempEnd.value) out.push('in')
  if (c.key === todayStr()) out.push('today')
  return out
}

function pick(c) {
  if (c.blank) return
  activeShortcut.value = 'custom'
  if (!tempStart.value || tempEnd.value || c.key < tempStart.value) {
    tempStart.value = c.key
    tempEnd.value = ''
  } else {
    tempEnd.value = c.key
  }
}

function goMonth(delta) {
  let m = leftMonth.value + delta, y = leftYear.value
  if (m < 0) { m = 11; y-- }
  if (m > 11) { m = 0; y++ }
  leftMonth.value = m
  leftYear.value = y
}
function prevMonth() { goMonth(-1) }
function nextMonth() { goMonth(1) }
function prevYear() { leftYear.value-- }
function nextYear() { leftYear.value++ }

function applyShortcut(key) {
  activeShortcut.value = key
  if (key === 'custom') return
  const t = new Date()
  const today = todayStr()
  tempStartTime.value = '00:00:00'
  tempEndTime.value = '23:59:59'
  if (key === 'today') {
    tempStart.value = today; tempEnd.value = today
  } else if (key === 'yesterday') {
    const y = shiftDay(t, -1); tempStart.value = y; tempEnd.value = y
  } else if (key === '7d') {
    tempStart.value = shiftDay(t, -6); tempEnd.value = today
  } else if (key === '30d') {
    tempStart.value = shiftDay(t, -29); tempEnd.value = today
  } else if (key === 'thisMonth') {
    tempStart.value = fmt(t.getFullYear(), t.getMonth(), 1); tempEnd.value = today
  } else if (key === 'lastMonth') {
    const lm = new Date(t.getFullYear(), t.getMonth() - 1, 1)
    const last = new Date(lm.getFullYear(), lm.getMonth() + 1, 0).getDate()
    tempStart.value = fmt(lm.getFullYear(), lm.getMonth(), 1)
    tempEnd.value = fmt(lm.getFullYear(), lm.getMonth(), last)
    leftYear.value = lm.getFullYear(); leftMonth.value = lm.getMonth()
  }
}

function syncFromModel() {
  const s = props.modelValue?.start || '', e = props.modelValue?.end || ''
  const sd = parseDateStr(s), ed = parseDateStr(e)
  tempStart.value = sd ? fmt(sd.y, sd.m, sd.d) : ''
  tempEnd.value = ed ? fmt(ed.y, ed.m, ed.d) : ''
  tempStartTime.value = sd && s.length >= 19 ? s.slice(11, 19) : '00:00:00'
  tempEndTime.value = ed && e.length >= 19 ? e.slice(11, 19) : '23:59:59'
  if (sd) { leftYear.value = sd.y; leftMonth.value = sd.m }
  activeShortcut.value = ''
}

function confirm() {
  const start = tempStart.value ? `${tempStart.value} ${tempStartTime.value || '00:00:00'}` : ''
  const end = tempEnd.value ? `${tempEnd.value} ${tempEndTime.value || '23:59:59'}` : ''
  emit('update:modelValue', { start, end })
  open.value = false
}
function clearAll() {
  tempStart.value = ''; tempEnd.value = ''
  tempStartTime.value = '00:00:00'; tempEndTime.value = '23:59:59'
  activeShortcut.value = ''
  emit('update:modelValue', { start: '', end: '' })
  open.value = false
}
function toggle() {
  open.value = !open.value
  if (open.value) syncFromModel()
}
function onDocClick(e) {
  if (open.value && root.value && !root.value.contains(e.target)) open.value = false
}
onMounted(() => document.addEventListener('click', onDocClick))
onBeforeUnmount(() => document.removeEventListener('click', onDocClick))
</script>

<style scoped>
.drp { position: relative; display: inline-block; }
.drp-trigger {
  display: inline-flex; align-items: center; gap: 8px;
  min-width: 240px; max-width: 340px; padding: 6px 10px; font-size: 12px; text-align: left;
  border: 1px solid var(--line); border-radius: 9px; background: #fff;
  color: var(--muted); cursor: pointer; transition: border-color .15s, box-shadow .15s;
}
.drp-trigger:hover { border-color: #cfd5e2; }
.drp-trigger.active { color: var(--text); }
.drp-ico { font-size: 15px; color: var(--primary); }
.drp-text { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.drp-caret { color: var(--muted); font-size: 11px; }
.drp-panel {
  position: absolute; top: calc(100% + 6px); left: 0; z-index: 60;
  background: var(--card); border: 1px solid var(--line); border-radius: 12px;
  box-shadow: 0 12px 36px rgba(30, 36, 51, .14); overflow: hidden;
}
.drp-body { display: flex; }
.drp-shortcuts {
  width: 104px; flex: none; padding: 12px 8px;
  border-right: 1px solid var(--line-soft); background: var(--line-soft);
  display: flex; flex-direction: column; gap: 2px;
}
.drp-sh-title { font-size: 11px; color: var(--muted); padding: 2px 8px 6px; }
.drp-shortcuts button {
  border: none; background: transparent; padding: 7px 10px; border-radius: 7px;
  font-size: 12px; color: var(--text-2); text-align: left; cursor: pointer;
}
.drp-shortcuts button:hover { background: #fff; }
.drp-shortcuts button.cur { background: var(--primary-soft); color: var(--primary); font-weight: 600; }
.drp-cal-area { padding: 12px 14px 6px; }
.drp-nav { display: flex; align-items: center; gap: 4px; margin-bottom: 8px; }
.drp-navbtn {
  width: 26px; height: 26px; padding: 0; border: none; border-radius: 6px;
  background: transparent; color: var(--text-2); font-size: 14px; cursor: pointer;
}
.drp-navbtn:hover { background: var(--line-soft); }
.drp-nav-title { font-size: 13px; font-weight: 600; color: var(--text); min-width: 96px; text-align: center; }
.drp-nav-gap { flex: 1; }
.drp-months { display: flex; gap: 20px; }
.drp-month { width: 252px; }
.drp-week, .drp-grid { display: grid; grid-template-columns: repeat(7, 1fr); }
.drp-week span { text-align: center; font-size: 11px; color: var(--muted); padding: 4px 0; }
.drp-cell {
  display: flex; align-items: center; justify-content: center;
  height: 32px; font-size: 12px; color: var(--text); cursor: pointer;
  border-radius: 6px; user-select: none;
}
.drp-cell.blank { cursor: default; }
.drp-cell:not(.blank):hover { background: var(--primary-soft); }
.drp-cell.in { background: var(--primary-soft); border-radius: 0; }
.drp-cell.today { box-shadow: inset 0 0 0 1px var(--line); }
.drp-cell.start, .drp-cell.end {
  background: var(--primary); color: #fff; font-weight: 600;
}
.drp-cell.start { border-radius: 6px 0 0 6px; }
.drp-cell.end { border-radius: 0 6px 6px 0; }
.drp-cell.start.end { border-radius: 6px; }
.drp-foot {
  display: flex; align-items: flex-end; gap: 12px; flex-wrap: wrap;
  padding: 12px 14px; border-top: 1px solid var(--line-soft); background: var(--bg);
}
.drp-timefield { display: flex; flex-direction: column; gap: 4px; }
.drp-timefield label { font-size: 11px; color: var(--muted); }
.drp-timefield input {
  padding: 6px 8px; font-size: 13px; border: 1px solid var(--line);
  border-radius: 7px; background: #fff; color: var(--text); color-scheme: light;
}
.drp-tilde { align-self: flex-end; padding-bottom: 8px; color: var(--muted); }
.drp-foot-sep { flex: 1; }
.drp-btn {
  padding: 7px 16px; font-size: 12px; border-radius: 7px; cursor: pointer;
}
.drp-btn.ghost { background: #fff; border: 1px solid var(--line); color: var(--text-2); }
.drp-btn.primary { background: var(--primary); border: 1px solid transparent; color: #fff; }
</style>
