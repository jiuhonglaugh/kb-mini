<template>
  <!-- 恢复 -->
  <section class="card compact">
    <div class="card-head">
      <div>
        <h2>从备份恢复</h2>
        <p class="sub">危险操作：恢复 SQLite 会覆盖当前数据库，请先停止写入并确保已另存当前数据。</p>
      </div>
    </div>
    <div class="restore-layout">
      <!-- 左：恢复操作 -->
      <div class="restore-left">
        <div class="field">
          <label>选择备份任务</label>
          <select v-model="restoreRun" @change="onRestoreRunChange">
            <option value="">请选择…</option>
            <option v-for="rid in runIds" :key="rid" :value="rid">{{ rid }}</option>
          </select>
        </div>
        <div class="field" style="margin-top:10px">
          <label>恢复来源</label>
          <select v-model="opt.source_remote">
            <option value="">本地产物（默认）</option>
            <option v-for="s in restoreSources" :key="s.name" :value="s.name">远程 · {{ s.name }}（{{ typeLabel(s.type) }}）</option>
          </select>
          <span class="hint" v-if="opt.source_remote">将先从「{{ opt.source_remote }}」拉回产物到本地，再执行恢复</span>
          <span class="hint" v-else-if="restoreSources.length">本地产物若已被清理，可选上方远程目标拉回后恢复</span>
        </div>
        <div class="restore-opts">
          <label><input v-model="opt.sqlite" type="checkbox" /> 恢复 SQLite 数据库（覆盖当前库）</label>
          <span class="hint" v-if="opt.sqlite">将恢复到原位置 backend/data/kb.sqlite3，无需指定路径</span>
          <label><input v-model="opt.files" type="checkbox" /> 恢复上传文件（源文档）</label>
          <span class="hint" v-if="opt.files">将恢复到原目录 backend/data/uploads，无需指定位置</span>
          <label v-if="cfg && cfg.database.postgres.enabled"><input v-model="opt.pg_clean" type="checkbox" /> PostgreSQL 恢复前先清空</label>
        </div>
        <button class="danger-solid" @click="doRestore" :disabled="!restoreRun || restoring">
          {{ restoring ? '恢复中…' : '确认恢复' }}
        </button>
        <div v-if="restoreResult" class="log-box"><pre>{{ restoreResult }}</pre></div>
      </div>
      <!-- 右：备份内容预览 -->
      <div class="restore-right">
        <div class="preview-head">
          <span>备份内容预览</span>
          <button class="mini" @click="loadInspect" :disabled="!restoreRun || inspecting"><RefreshCw :size="13" /> 刷新</button>
        </div>
        <div v-if="!restoreRun" class="preview-empty">选择备份任务后显示其内容</div>
        <div v-else-if="inspecting" class="preview-empty">正在读取备份内容…</div>
        <template v-else-if="inspectData">
          <div class="preview-hint">勾选下方节点，选择要恢复的内容（默认全选）。</div>
          <div class="preview-block">
            <div class="preview-block-head">
              <DatabaseBackup :size="14" /> <span>数据库 · 知识库与文档</span>
              <span class="preview-tags" v-if="inspectData.database.kinds.length">{{ inspectData.database.kinds.join(' / ') }}</span>
            </div>
            <div v-if="inspectData.database.available">
              <div v-if="!inspectData.database.tree.length" class="preview-empty">该备份不含知识库数据</div>
              <tree-node v-for="n in inspectData.database.tree" :key="n.key" :node="n" :depth="0" />
              <div class="table-picker" v-if="sysTables.length">
                <div class="table-picker-head">
                  <span class="fold-toggle" @click="showSysTables = !showSysTables">
                    <span class="fold-caret" :class="{ open: showSysTables }">▸</span>
                    系统数据表（用户 / 配置 / 日志等）
                  </span>
                  <button class="link-btn" v-if="showSysTables" @click="toggleAllTables">
                    {{ allTablesSelected ? '取消全选' : '全选' }}
                  </button>
                </div>
                <div v-if="showSysTables">
                  <label class="table-pick" v-for="t in sysTables" :key="t.name">
                    <input type="checkbox" v-model="selectedTables" :value="t.name" />
                    <span class="tp-name">{{ t.label }}</span>
                    <span class="tp-code">{{ t.name }}</span>
                    <span class="tp-count">{{ t.count }}</span>
                  </label>
                </div>
              </div>
            </div>
            <div v-else class="preview-empty">{{ inspectData.database.note || '无数据库内容' }}</div>
          </div>
          <div class="preview-block">
            <div class="preview-block-head">
              <FileArchive :size="14" /> <span>文件 · 源文档</span>
            </div>
            <div v-if="inspectData.files.available">
              <div v-if="!inspectData.files.tree.length" class="preview-empty">该备份不含文件</div>
              <tree-node v-for="n in inspectData.files.tree" :key="n.key" :node="n" :depth="0" />
            </div>
            <div v-else class="preview-empty">{{ inspectData.files.note || '无文件产物' }}</div>
          </div>
        </template>
      </div>
    </div>
  </section>
</template>

<script setup>
import { ref, reactive, computed, onMounted, provide } from 'vue'
import { get, post, toast, askConfirm } from '../../api'
import { DatabaseBackup, FileArchive, RefreshCw } from 'lucide-vue-next'
import TreeNode from '../../components/TreeNode.vue'
import { BASE, typeLabel } from './shared'

const props = defineProps({
  initialRun: { type: String, default: '' },
})

const cfg = ref(null)
const records = ref([])
const restoreRun = ref(props.initialRun || '')
const opt = reactive({ sqlite: false, files: false, pg_clean: false, source_remote: '' })
const restoring = ref(false)
const restoreResult = ref('')
const inspectData = ref(null)
const inspecting = ref(false)
const selectedTables = ref([])
const selectedKeys = ref(new Set())   // 树节点勾选：'kb:id' / 'doc:id' / 'path:xxx'
const showSysTables = ref(false)

const runIds = computed(() => {
  const set = new Set()
  for (const r of records.value) if (r.run_id) set.add(r.run_id)
  return [...set].sort().reverse()
})

// 当前选中的 run 实际备份成功过的远程目标（用于"从远程恢复"）
const restoreSources = computed(() => {
  const out = new Map()
  for (const r of records.value) {
    if (r.run_id !== restoreRun.value) continue
    if (r.scope === 'remote' && r.target_name && r.status === 'ok') {
      out.set(r.target_name, r.target_type)
    }
  }
  return [...out].map(([name, type]) => ({ name, type }))
})

// 系统数据表（知识库相关表已改由树勾选控制）
const sysTables = computed(() =>
  (inspectData.value?.database?.tables || []).filter(t => t.group !== 'kb'))

const allTablesSelected = computed(() => {
  const all = sysTables.value.map(t => t.name)
  return all.length > 0 && all.every(n => selectedTables.value.includes(n))
})

function toggleAllTables() {
  const all = sysTables.value.map(t => t.name)
  selectedTables.value = allTablesSelected.value ? [] : [...all]
}

// 递归收集树节点的 key，供勾选/解析
function collectKeys(n) {
  const out = n.key ? [n.key] : []
  for (const c of n.children || []) out.push(...collectKeys(c))
  return out
}
function allTreeKeys() {
  const d = inspectData.value
  if (!d) return []
  const out = []
  for (const n of (d.database?.tree || [])) out.push(...collectKeys(n))
  for (const n of (d.files?.tree || [])) out.push(...collectKeys(n))
  return out
}

// 供 TreeNode（递归组件）通过 inject 共享勾选状态
provide('treeSelection', {
  has: (key) => selectedKeys.value.has(key),
  someChildren: (node) => (node.children || []).reduce(
    (n, c) => n + collectKeys(c).filter(k => selectedKeys.value.has(k)).length, 0),
  toggle: (node, checked, keys) => {
    const next = new Set(selectedKeys.value)
    for (const k of (keys || collectKeys(node))) {
      if (checked) next.add(k); else next.delete(k)
    }
    selectedKeys.value = next
  },
})

// 从勾选的 key 解析出后端恢复参数
function selectedByPrefix(prefix) {
  const out = []
  for (const k of selectedKeys.value) {
    if (k.startsWith(prefix)) out.push(k.slice(prefix.length))
  }
  return out
}

async function loadInspect() {
  if (!restoreRun.value) { inspectData.value = null; return }
  inspecting.value = true
  try {
    const d = await get(BASE + '/inspect', { params: { run_id: restoreRun.value } })
    inspectData.value = d
    // 默认全选：所有树节点 + 所有系统表
    selectedKeys.value = new Set(allTreeKeys())
    selectedTables.value = (d?.database?.tables || [])
      .filter(t => t.group !== 'kb').map(t => t.name)
  } catch (e) {
    inspectData.value = null
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally {
    inspecting.value = false
  }
}

function onRestoreRunChange() {
  opt.source_remote = ''
  loadInspect()
}

async function doRestore() {
  if (!opt.sqlite && !opt.files) {
    toast('请至少选择一项恢复内容', 'error')
    return
  }
  // 解析勾选范围
  const kbIds = selectedByPrefix('kb:').map(x => parseInt(x, 10)).filter(n => !isNaN(n))
  const docIds = selectedByPrefix('doc:').map(x => parseInt(x, 10)).filter(n => !isNaN(n))
  const filePaths = selectedByPrefix('path:')
  if (opt.sqlite && kbIds.length === 0 && docIds.length === 0 && selectedTables.value.length === 0) {
    toast('请至少勾选要恢复的知识库、文档或系统数据表', 'error')
    return
  }
  if (opt.files && filePaths.length === 0) {
    toast('请至少勾选要恢复的文件', 'error')
    return
  }
  let msg = '确认恢复？这会覆盖当前数据，操作不可撤销。'
  if (opt.sqlite && (kbIds.length || docIds.length)) {
    msg += `\n将恢复 ${kbIds.length} 个知识库、${docIds.length} 个文档（自动带上其关联切片）。`
  }
  const ok = await askConfirm(msg, '危险操作', '确认恢复', true)
  if (!ok) return
  restoring.value = true
  restoreResult.value = ''
  try {
    const payload = { run_id: restoreRun.value }
    if (opt.sqlite) {
      payload.sqlite = true
      payload.tables = [...selectedTables.value]
      payload.kb_ids = kbIds
      payload.doc_ids = docIds
    }
    if (opt.files) {
      payload.restore_files = true
      payload.file_paths = filePaths
    }
    payload.pg_clean = opt.pg_clean
    if (opt.source_remote) payload.source_remote = opt.source_remote
    const d = await post(BASE + '/restore', payload, { silent: true })
    restoreResult.value = (d?.data?.actions || []).join('\n') || JSON.stringify(d, null, 2)
    toast('恢复完成', 'success')
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally {
    restoring.value = false
  }
}

onMounted(async () => {
  try {
    const d = await get(BASE + '/records')
    records.value = d?.data || []
  } catch (e) { /* 失败原因已由 api 层统一提示（含标题） */ }
  try {
    cfg.value = await get(BASE + '/config')
  } catch (e) { /* 失败原因已由 api 层统一提示（含标题） */ }
  if (restoreRun.value) loadInspect()
})
</script>

<style scoped>
.card { background: var(--card-bg, #fff); border: 1px solid var(--line); border-radius: 14px; padding: 22px 24px; margin-bottom: 18px; }
.card.compact { padding: 16px 18px; }
.card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; margin-bottom: 18px; }
.card.compact .card-head { margin-bottom: 12px; }
.card-head h2 { font-size: 16px; margin-bottom: 4px; }
.sub { font-size: 12.5px; color: var(--muted); line-height: 1.6; }

/* 表单基础 */
.field { margin-bottom: 8px; }
.field label { display: block; font-size: 11.5px; color: var(--text-2); margin-bottom: 4px; font-weight: 600; }
.field input, .field select { width: 100%; padding: 5px 8px; font-size: 12px; height: 32px; }
.field .hint { display: block; font-size: 10.5px; color: var(--muted); margin-top: 3px; }
input[type="checkbox"] { width: 15px; height: 15px; accent-color: var(--primary); }

.log-box { background: var(--bg); border: 1px solid var(--line); border-radius: 9px; padding: 12px 14px; margin: 12px 0; max-height: 240px; overflow: auto; }
.log-box pre { font-size: 11.5px; color: var(--text-2); white-space: pre-wrap; word-break: break-all; margin: 0; }

.mini { display: inline-flex; align-items: center; gap: 4px; padding: 5px 9px; font-size: 11px; border: 1px solid var(--line); background: var(--bg); border-radius: 6px; cursor: pointer; color: var(--text-2); }
.mini:hover { background: var(--line-soft); }
button:disabled { opacity: .5; cursor: not-allowed; }

.restore-opts { display: flex; flex-direction: column; gap: 10px; margin: 14px 0; padding: 12px 14px; background: var(--line-soft); border-radius: 9px; }
.restore-opts > label { display: flex; align-items: center; gap: 8px; font-size: 12.5px; font-weight: 600; }
.restore-opts .field { margin: 0; max-width: 480px; }
.restore-opts + button { display: inline-flex; align-items: center; gap: 6px; }
.danger-solid { background: var(--danger); color: #fff; border-color: transparent; }
.danger-solid:hover:not(:disabled) { background: #cf3a3f; color: #fff; border-color: transparent; }

/* 恢复页：左操作 / 右内容预览 */
.restore-layout { display: grid; grid-template-columns: minmax(320px, 1fr) minmax(340px, 1fr); gap: 18px; align-items: start; }
.restore-left { min-width: 0; }
.restore-right { min-width: 0; border: 1px solid var(--line); border-radius: 10px; background: var(--bg-soft, var(--line-soft)); padding: 12px 14px; max-height: 560px; overflow: auto; }
.preview-head { display: flex; align-items: center; justify-content: space-between; font-size: 13px; font-weight: 700; margin-bottom: 10px; }
.preview-empty { color: var(--muted); font-size: 11.5px; padding: 10px 4px; }
.preview-hint { color: var(--muted); font-size: 11px; margin-bottom: 8px; }
.fold-toggle { display: inline-flex; align-items: center; gap: 5px; cursor: pointer; user-select: none; }
.fold-caret { display: inline-block; color: var(--muted); transition: transform .12s; font-size: 12px; }
.fold-caret.open { transform: rotate(90deg); }
.preview-block { margin-bottom: 12px; }
.preview-block:last-child { margin-bottom: 0; }
.preview-block-head { display: flex; align-items: center; gap: 6px; font-size: 12.5px; font-weight: 700; padding: 6px 6px 8px; border-bottom: 1px solid var(--line); margin-bottom: 4px; }
.preview-block-head svg { color: var(--primary); }
.preview-tags { margin-left: auto; font-size: 10px; color: var(--muted); font-weight: 500; }
.table-picker { margin-top: 10px; padding-top: 8px; border-top: 1px dashed var(--line); }
.table-picker-head { display: flex; align-items: center; justify-content: space-between; font-size: 11.5px; font-weight: 600; color: var(--text-2); margin-bottom: 6px; }
.link-btn { border: none; background: none; color: var(--primary); font-size: 11px; cursor: pointer; padding: 2px 4px; }
.link-btn:hover { text-decoration: underline; }
.table-pick { display: flex; align-items: center; gap: 6px; padding: 3px 6px; border-radius: 5px; font-size: 11.5px; cursor: pointer; }
.table-pick:hover { background: var(--line-soft); }
.table-pick input { accent-color: var(--primary); flex: none; }
.tp-name { font-weight: 600; min-width: 62px; }
.tp-code { color: var(--muted); font-size: 10px; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tp-count { color: var(--muted); font-size: 10.5px; flex: none; }

@media (max-width: 860px) { .restore-layout { grid-template-columns: 1fr; } .restore-right { max-height: 400px; } }
@media (max-width: 720px) { .card-head { flex-direction: column; } }
</style>
