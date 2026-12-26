<template>
  <!-- 导出弹窗 -->
  <Teleport to="body">
    <transition name="cfm2">
      <div v-if="exportOpen" class="cfm2-mask" @click.self="exportOpen = false">
        <div class="io-box" role="dialog">
          <button class="cfm2-x" @click="exportOpen = false" title="关闭"><span class="x-glyph">×</span></button>
          <div class="diff-head">
            <div class="diff-ic"><FileJson2 :size="22" /></div>
            <div class="diff-ttl">
              <h3>导出{{ label }}</h3>
              <p>勾选要分享的{{ isParse ? '解析方法' : '方法' }}或整个分组，导出为 JSON 文件。内置方法不会被导出。</p>
            </div>
          </div>
          <div class="io-toolbar">
            <span class="io-selected">已选 <b>{{ exportSel.size }}</b> / {{ methods.length }} 个方法</span>
            <div class="io-bulk">
              <button @click="toggleExportAll">{{ exportSel.size === methods.length ? '清空' : '全选' }}</button>
            </div>
          </div>
          <div class="io-list">
            <template v-for="sec in exportSections" :key="sec.key">
              <div class="io-group">
                <button class="io-group-head" @click="toggleExportGroup(sec.gid)">
                  <span class="cbox" :class="{ 'checked-c': isExportGroupAll(sec.gid) }"><Check :size="12" :stroke-width="3" v-if="isExportGroupAll(sec.gid)" /></span>
                  <Layers3 :size="13" />
                  <span>{{ sec.label }}</span>
                  <span class="io-gcount">{{ sec.methods.length }}</span>
                </button>
                <div class="io-group-body">
                  <button v-for="m in sec.methods" :key="m.id" class="io-item"
                    :class="{ checked: exportSel.has(m.id) }" @click="toggleExportSel(m.id)">
                    <span class="cbox" :class="{ 'checked-c': exportSel.has(m.id) }"><Check :size="12" :stroke-width="3" v-if="exportSel.has(m.id)" /></span>
                    <span class="io-item-name">{{ m.name }}</span>
                    <span class="io-item-types">{{ typesText(m) }}</span>
                  </button>
                </div>
              </div>
            </template>
            <div v-if="!methods.length" class="io-empty">还没有可导出的自定义{{ isParse ? '解析方法' : '方法' }}</div>
          </div>
          <div class="cfm2-actions">
            <button class="secondary" @click="exportOpen = false">取消</button>
            <button class="primary" @click="doExport"><Download :size="14" /> 导出 JSON</button>
          </div>
        </div>
      </div>
    </transition>
  </Teleport>

  <!-- 导入弹窗 -->
  <Teleport to="body">
    <transition name="cfm2">
      <div v-if="importOpen" class="cfm2-mask" @click.self="importOpen = false">
        <div class="io-box" role="dialog">
          <button class="cfm2-x" @click="importOpen = false" title="关闭"><span class="x-glyph">×</span></button>
          <div class="diff-head">
            <div class="diff-ic"><Upload :size="22" /></div>
            <div class="diff-ttl">
              <h3>导入{{ label }}</h3>
              <p>选择他人分享的 JSON 文件，勾选要导入的方法，并指定遇到同名方法时的处理方式。</p>
            </div>
          </div>
          <div class="io-file" :class="{ drag: importDragOver }" @click="triggerImportFile"
            @dragover.prevent="importDragOver = true" @dragleave.prevent="importDragOver = false"
            @drop.prevent="onImportDrop">
            <input ref="importFileInput" type="file" accept=".json,application/json" @change="onImportFile" hidden />
            <FolderOpen :size="18" />
            <span class="io-file-main">{{ importData ? '重新选择文件' : '点击选择 JSON 文件，或将文件拖拽到此处' }}</span>
            <span class="io-file-sub">仅支持 .json 文件</span>
          </div>
          <div v-if="importErr" class="io-err"><AlertTriangle :size="14" /> {{ importErr }}</div>
          <template v-if="importData">
            <div class="io-strategy">
              <span class="ios-label">遇到同名方法时</span>
              <div class="ios-opts">
                <button v-for="opt in STRATEGIES" :key="opt.value" class="ios-opt"
                  :class="{ active: importStrategy === opt.value }" @click="importStrategy = opt.value">
                  {{ opt.label }}
                </button>
              </div>
              <div class="ios-hint">{{ currentStrategyHint }}</div>
            </div>
            <div class="io-toolbar">
              <span class="io-selected">已选 <b>{{ importSel.size }}</b> / {{ importData.methods.length }} 个方法</span>
              <div class="io-bulk">
                <button @click="toggleImportAll">{{ importSel.size === importData.methods.length ? '清空' : '全选' }}</button>
              </div>
            </div>
            <div class="io-list">
              <div class="io-group">
                <button class="io-group-head" @click="toggleImportGroup('')">
                  <span class="cbox" :class="{ 'checked-c': isImportGroupAll('') }"><Check :size="12" :stroke-width="3" v-if="isImportGroupAll('')" /></span>
                  <Layers3 :size="13" />
                  <span>未分组</span>
                  <span class="io-gcount">{{ importGroupMethods('').length }}</span>
                </button>
                <div class="io-group-body">
                  <button v-for="m in importGroupMethods('')" :key="m._i" class="io-item"
                    :class="{ checked: importSel.has(m._i) }" @click="toggleImportSel(m._i)">
                    <span class="cbox" :class="{ 'checked-c': importSel.has(m._i) }"><Check :size="12" :stroke-width="3" v-if="importSel.has(m._i)" /></span>
                    <span class="io-item-name">{{ m.name }}</span>
                    <span class="io-item-types">{{ typesText(m) }}</span>
                  </button>
                </div>
              </div>
              <div v-for="g in importGroups" :key="g.id" class="io-group">
                <button class="io-group-head" @click="toggleImportGroup(g.id)">
                  <span class="cbox" :class="{ 'checked-c': isImportGroupAll(g.id) }"><Check :size="12" :stroke-width="3" v-if="isImportGroupAll(g.id)" /></span>
                  <Layers3 :size="13" />
                  <span>{{ g.name }}</span>
                  <span class="io-gcount">{{ importGroupMethods(g.id).length }}</span>
                </button>
                <div class="io-group-body">
                  <button v-for="m in importGroupMethods(g.id)" :key="m._i" class="io-item"
                    :class="{ checked: importSel.has(m._i) }" @click="toggleImportSel(m._i)">
                    <span class="cbox" :class="{ 'checked-c': importSel.has(m._i) }"><Check :size="12" :stroke-width="3" v-if="importSel.has(m._i)" /></span>
                    <span class="io-item-name">{{ m.name }}</span>
                    <span class="io-item-types">{{ typesText(m) }}</span>
                  </button>
                </div>
              </div>
            </div>
          </template>
          <div v-else class="io-placeholder">选择文件后可预览其中的方法</div>
          <div v-if="importConflictCount" class="io-conflict">
            <AlertTriangle :size="13" /> 所选方法中有 <b>{{ importConflictCount }}</b> 个与你现有方法同名，将按「{{ importStrategyLabel }}」处理
          </div>
          <div class="cfm2-actions">
            <button class="secondary" @click="importOpen = false">取消</button>
            <button class="primary" :disabled="!importData || !importSel.size" @click="confirmImport"><Upload :size="14" /> 确认导入</button>
          </div>
        </div>
      </div>
    </transition>
  </Teleport>
</template>

<script setup>
// 方法导入 / 导出弹窗（切块方法 chunk 与解析方法 parse 共用）
// - 本组件负责：导出勾选与下载、导入文件解析与勾选、同名策略选择
// - 导入确认后只抛出 import 事件（{ chosen, groups, strategy }），由父组件把结果写回本地数据并持久化
import { ref, computed, nextTick } from 'vue'
import { FileJson2, Upload, FolderOpen, Download, AlertTriangle, Check, Layers3 } from 'lucide-vue-next'
import { toast } from '../../api'

const props = defineProps({
  kind: { type: String, default: 'chunk' },       // chunk=切块方法 / parse=解析方法
  methods: { type: Array, default: () => [] },    // 可导出的自定义方法（非内置）
  groups: { type: Array, default: () => [] },     // 当前范围内的自定义分组
})
const emit = defineEmits(['import'])

const isParse = computed(() => props.kind === 'parse')
const label = computed(() => (isParse.value ? '解析方法' : '切块方法'))
const EXPORT_FORMAT = computed(() => (isParse.value ? 'kb-parse-methods' : 'kb-chunk-methods'))
const EXPORT_VERSION = 1
const STRATEGIES = [
  { value: 'skip', label: '跳过', hint: '同名方法不导入，保留你现有的' },
  { value: 'rename', label: '改名保存', hint: '同名方法自动加「(导入)」后缀，作为新副本保存' },
  { value: 'overwrite', label: '覆盖', hint: '用导入的方法替换你现有的同名方法（代码、类型、分组都会更新）' },
]

const exportOpen = ref(false)
const exportSel = ref(new Set())      // 待导出的方法 id
const importOpen = ref(false)
const importData = ref(null)          // { groups, methods }
const importSel = ref(new Set())      // 待导入的方法索引
const importErr = ref('')
const importDragOver = ref(false)
const importFileInput = ref(null)
const importStrategy = ref('rename')

// 导出弹窗分区：未分组 → 各自定义分组
const exportSections = computed(() => {
  const out = []
  const ungrouped = props.methods.filter(m => !m.groupId)
  if (ungrouped.length) out.push({ key: '__ungrouped__', gid: '', label: '未分组', methods: ungrouped })
  for (const g of props.groups.slice().sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0))) {
    const ms = props.methods.filter(m => m.groupId === g.id)
    if (ms.length) out.push({ key: g.id, gid: g.id, label: g.name, methods: ms })
  }
  return out
})
const importGroups = computed(() => importData.value?.groups || [])
// 所选方法中与现有自定义方法同名的数量
const importConflictCount = computed(() => {
  if (!importData.value) return 0
  const names = new Set(props.methods.map(m => m.name))
  return importData.value.methods.filter((m, i) => importSel.value.has(i) && names.has(m.name)).length
})
const importStrategyLabel = computed(() => STRATEGIES.find(s => s.value === importStrategy.value)?.label || '')
const currentStrategyHint = computed(() => STRATEGIES.find(s => s.value === importStrategy.value)?.hint || '')

function typesText(m) {
  const s = (m.types || []).join(' / ')
  return s || (isParse.value ? '全部类型' : '')
}

function openExport() {
  exportSel.value = new Set(props.methods.map(m => m.id))  // 默认全选
  exportOpen.value = true
}
function openImport() {
  importData.value = null; importErr.value = ''; importSel.value = new Set()
  importStrategy.value = 'rename'; importDragOver.value = false
  importOpen.value = true
  nextTick(() => { if (importFileInput.value) importFileInput.value.value = '' })
}

function toggleExportSel(id) {
  const s = new Set(exportSel.value)
  s.has(id) ? s.delete(id) : s.add(id)
  exportSel.value = s
}
function exportGroupMethods(gid) {
  return props.methods.filter(m => (m.groupId || '') === gid)
}
function isExportGroupAll(gid) {
  const ms = exportGroupMethods(gid)
  return ms.length > 0 && ms.every(m => exportSel.value.has(m.id))
}
function toggleExportGroup(gid) {
  const ms = exportGroupMethods(gid)
  const all = ms.length > 0 && ms.every(m => exportSel.value.has(m.id))
  const s = new Set(exportSel.value)
  ms.forEach(m => all ? s.delete(m.id) : s.add(m.id))
  exportSel.value = s
}
function toggleExportAll() {
  exportSel.value = exportSel.value.size === props.methods.length
    ? new Set() : new Set(props.methods.map(m => m.id))
}
function doExport() {
  const ms = props.methods.filter(m => exportSel.value.has(m.id))
  if (!ms.length) { toast('请至少选择一个方法', 'error'); return }
  const usedGids = new Set(ms.map(m => m.groupId || '').filter(Boolean))
  const gs = props.groups.filter(g => usedGids.has(g.id))
  const methods = isParse.value
    ? ms.map(m => ({
      name: m.name, code: m.code || '',
      types: (m.types || []).slice(0, 1),
      group_id: m.groupId || '', sort_order: m.sortOrder || 0,
    }))
    : ms.map(m => ({
      name: m.name, types: m.types || [],
      code: m.committedCode || '', draft_code: m.savedCode || '',
      enabled: !!m.enabled, group_id: m.groupId || '', sort_order: m.sortOrder || 0,
    }))
  const pkg = {
    format: EXPORT_FORMAT.value, version: EXPORT_VERSION,
    exported_at: new Date().toISOString(),
    groups: gs.map(g => ({ id: g.id, name: g.name, sort_order: g.sort_order || 0 })),
    methods,
  }
  const blob = new Blob([JSON.stringify(pkg, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${label.value}_${new Date().toISOString().slice(0, 10)}.json`
  document.body.appendChild(a); a.click(); document.body.removeChild(a)
  URL.revokeObjectURL(url)
  exportOpen.value = false
  toast(isParse.value
    ? `已导出 ${ms.length} 个解析方法、${gs.length} 个分组`
    : `已导出 ${ms.length} 个方法、${gs.length} 个分组`, 'success')
}

function triggerImportFile() { importFileInput.value?.click() }
function onImportFile(e) { readImportFile(e.target.files?.[0]) }
function onImportDrop(e) {
  importDragOver.value = false
  readImportFile(e.dataTransfer?.files?.[0])
}
function readImportFile(file) {
  if (!file) return
  importErr.value = ''; importData.value = null; importSel.value = new Set()
  const reader = new FileReader()
  reader.onload = () => {
    try {
      const pkg = JSON.parse(String(reader.result))
      if (!pkg || pkg.format !== EXPORT_FORMAT.value || !Array.isArray(pkg.methods)) {
        throw new Error(`不是有效的${label.value}导出文件`)
      }
      let ms = pkg.methods.filter(m => m && typeof m.name === 'string' && m.name.trim())
      if (isParse.value) {
        // 解析方法一个方法只绑定一种文件类型
        ms = ms.map(m => ({
          ...m,
          types: Array.isArray(m.types) ? m.types.slice(0, 1)
            : (typeof m.types === 'string' ? [m.types] : []),
        }))
      }
      if (!ms.length) throw new Error('文件中没有可导入的方法')
      const gs = Array.isArray(pkg.groups) ? pkg.groups : []
      importData.value = { groups: gs, methods: ms }
      importSel.value = new Set(ms.map((_, i) => i))  // 用索引作选择标识
    } catch (err) {
      importErr.value = '解析失败：' + (err.message || '文件格式错误')
    }
  }
  reader.readAsText(file)
}
function toggleImportSel(i) {
  const s = new Set(importSel.value)
  s.has(i) ? s.delete(i) : s.add(i)
  importSel.value = s
}
function importGroupMethods(gid) {
  return (importData.value?.methods || []).map((m, i) => ({ ...m, _i: i })).filter(m => (m.group_id || '') === gid)
}
function isImportGroupAll(gid) {
  const ms = importGroupMethods(gid)
  return ms.length > 0 && ms.every(m => importSel.value.has(m._i))
}
function toggleImportGroup(gid) {
  const ms = importGroupMethods(gid)
  const all = ms.length > 0 && ms.every(m => importSel.value.has(m._i))
  const s = new Set(importSel.value)
  ms.forEach(m => all ? s.delete(m._i) : s.add(m._i))
  importSel.value = s
}
function toggleImportAll() {
  const total = importData.value?.methods.length || 0
  importSel.value = importSel.value.size === total ? new Set() : new Set(Array.from({ length: total }, (_, i) => i))
}
function confirmImport() {
  if (!importData.value) return
  const chosen = importData.value.methods.filter((_, i) => importSel.value.has(i))
  if (!chosen.length) { toast('请至少选择一个要导入的方法', 'error'); return }
  const payload = { chosen, groups: importData.value.groups, strategy: importStrategy.value }
  importOpen.value = false
  emit('import', payload)
}

defineExpose({ openExport, openImport })
</script>

<style scoped>
/* 弹窗通用（Teleport 到 body，scoped 样式仍作用于本组件渲染的节点） */
.cfm2-mask { position: fixed; inset: 0; z-index: 2000; background: rgba(15,18,32,.5); backdrop-filter: blur(4px); display: flex; align-items: center; justify-content: center; padding: 20px; }
.cfm2-x { position: absolute; top: 14px; right: 14px; border: 1px solid #d5dae5 !important; background: #fff !important; color: #1e2433 !important; width: 30px; height: 30px; border-radius: 8px; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; transition: background .15s, color .15s; padding: 0; }
.cfm2-x .x-glyph { font-size: 22px; line-height: 1; font-weight: 400; color: #1e2433; margin-top: -3px; }
.cfm2-x:hover { background: var(--danger) !important; color: #fff !important; border-color: var(--danger) !important; transform: none; }
.cfm2-x:hover .x-glyph { color: #fff; }
.cfm2-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 20px; }
.cfm2-actions button { min-width: 86px; }
.cfm2-enter-active, .cfm2-leave-active { transition: opacity .18s; }
.cfm2-enter-from, .cfm2-leave-to { opacity: 0; }

.diff-head { display: flex; align-items: center; gap: 13px; margin-bottom: 14px; padding-right: 30px; }
.diff-ic { width: 44px; height: 44px; border-radius: 12px; display: inline-flex; align-items: center; justify-content: center; background: var(--primary-soft); color: var(--primary); flex-shrink: 0; }
.diff-ttl h3 { font-size: 18px; margin-bottom: 4px; }
.diff-ttl p { font-size: 12.5px; color: var(--text-2); }

/* 导入 / 导出 */
.io-box { width: min(560px, 94vw); max-height: 86vh; display: flex; flex-direction: column; background: var(--card-bg, #fff); border-radius: 14px; box-shadow: 0 20px 60px rgba(0,0,0,.25); padding: 22px; box-sizing: border-box; position: relative; }
.io-toolbar { display: flex; align-items: center; justify-content: space-between; margin: 14px 0 8px; }
.io-selected { font-size: 12.5px; color: var(--text-2); }
.io-selected b { color: var(--primary); }
.io-bulk button { border: none; background: var(--line-soft); color: var(--text-2); border-radius: 6px; padding: 4px 12px; font-size: 12px; cursor: pointer; }
.io-bulk button:hover { background: var(--primary-soft); color: var(--primary); }
.io-list { flex: 1; min-height: 120px; overflow: auto; display: flex; flex-direction: column; gap: 8px; }
.io-group { border: 1px solid var(--line); border-radius: 9px; overflow: hidden; }
.io-group-head { width: 100%; display: flex; align-items: center; gap: 7px; padding: 8px 10px; border: none; background: var(--line-soft); color: var(--text); font-size: 12.5px; font-weight: 600; cursor: pointer; text-align: left; }
.io-group-head > svg { color: var(--primary); }
.io-gcount { margin-left: auto; background: var(--card-bg, #fff); color: var(--muted); border-radius: 20px; padding: 0 7px; font-size: 11px; }
.io-group-body { display: flex; flex-direction: column; padding: 5px; gap: 2px; }
.io-item { display: flex; align-items: center; gap: 8px; width: 100%; padding: 6px 8px; border: none; background: transparent; border-radius: 6px; cursor: pointer; color: var(--text); text-align: left; }
.io-item:hover { background: var(--line-soft); }
.io-item.checked { background: var(--primary-soft); }
.cbox { width: 16px; height: 16px; border-radius: 4px; border: 1.5px solid var(--line); display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; background: var(--card-bg, #fff); color: #fff; transition: all .12s; }
.io-item .cbox.checked-c, .io-group-head .cbox.checked-c { background: var(--primary); border-color: var(--primary); color: #fff; }
.io-item-name { font-size: 12.5px; }
.io-item-types { margin-left: auto; font-size: 10.5px; color: var(--muted); }
.io-empty, .io-placeholder { color: var(--muted); font-size: 12.5px; text-align: center; padding: 26px 0; }
.io-file { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 5px; margin-top: 14px; padding: 18px 14px; border: 2px dashed var(--line); border-radius: 11px; color: var(--muted); font-size: 13px; cursor: pointer; transition: all .15s; text-align: center; }
.io-file > svg { color: var(--primary); }
.io-file:hover, .io-file.drag { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); }
.io-file-main { color: var(--text-2); font-size: 13px; }
.io-file-sub { font-size: 11px; color: var(--muted); }
.io-file input { display: none; }
.io-err { display: flex; align-items: center; gap: 6px; margin-top: 10px; padding: 8px 10px; border-radius: 7px; background: #fdeaea; color: #d14343; font-size: 12px; }
.io-strategy { margin: 14px 0 4px; padding: 11px 12px; border: 1px solid var(--line); border-radius: 9px; background: var(--bg); }
.ios-label { font-size: 12px; font-weight: 600; color: var(--text); }
.ios-opts { display: flex; gap: 6px; margin-top: 8px; }
.ios-opt { flex: 1; padding: 6px 8px; border: 1px solid var(--line); background: var(--card-bg, #fff); color: var(--text-2); border-radius: 7px; font-size: 12px; cursor: pointer; }
.ios-opt:hover { border-color: var(--primary); }
.ios-opt.active { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); font-weight: 600; }
.ios-hint { margin-top: 8px; font-size: 11.5px; color: var(--muted); line-height: 1.5; }
.io-conflict { display: flex; align-items: center; gap: 6px; margin-top: 12px; padding: 8px 10px; border-radius: 7px; background: #fff6e5; color: #9a6700; font-size: 12px; }
.io-conflict b { color: #b45309; }
.io-box .cfm2-actions { margin-top: 16px; }
</style>
