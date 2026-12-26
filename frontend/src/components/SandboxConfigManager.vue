<template>
  <div class="sandbox-wrap">
    <div class="card sandbox-card">
      <div class="sc-head">
        <div class="hicon"><ShieldCheck :size="20" /></div>
        <div class="sc-head-text">
          <h3>自定义解析沙箱 <span v-if="scope === 'global'" class="global-tag" title="接口响应 scope=global">全局生效</span></h3>
          <p>控制"自定义解析"能用哪些 Python 包、禁止哪些危险操作。全局配置，对所有用户生效，修改后重新运行解析即生效。</p>
        </div>
      </div>

      <div class="sub-tabs">
        <button :class="{ active: tab === 'packages' }" @click="tab = 'packages'">
          <Package :size="15" /> 包白名单 <span class="tab-badge">{{ cfg.allowed_packages.length }}</span>
        </button>
        <button :class="{ active: tab === 'blocked' }" @click="tab = 'blocked'">
          <Ban :size="15" /> 禁止操作 <span class="tab-badge">{{ blockedCount }}</span>
        </button>
        <button :class="{ active: tab === 'runtime' }" @click="tab = 'runtime'">
          <SlidersHorizontal :size="15" /> 运行参数
        </button>
      </div>

      <div class="sc-body">
        <!-- 包白名单 -->
        <div v-show="tab === 'packages'" class="panel">
          <div class="panel-head">
            <b>允许使用的包</b>
            <span class="muted">仅放行的包能在解析代码里 import（按顶层包名匹配）</span>
          </div>
          <div class="pkg-grid">
            <label v-for="p in catalog.packages" :key="p.name" class="pkg-item"
                   :class="{ on: cfg.allowed_packages.includes(p.name) }" :title="p.note">
              <input type="checkbox" :checked="cfg.allowed_packages.includes(p.name)" @change="togglePkg(p.name, $event)" />
              <span class="pkg-switch"></span>
              <span class="pkg-name">{{ p.name }}</span>
              <span class="pkg-desc">{{ pkgDesc(p) }}</span>
            </label>
          </div>
          <div class="custom-pkg">
            <input v-model="newPkg" placeholder="自定义包名（顶层），如 bs4" @keyup.enter="addPkg" />
            <button class="ghost small" @click="addPkg">+ 添加</button>
          </div>
          <div v-if="customPackages.length" class="custom-pkg-list">
            <span v-for="p in customPackages" :key="p" class="pkg-chip">
              {{ p }} <button class="chip-x" @click="removePkg(p)" title="移除">×</button>
            </span>
          </div>
        </div>

        <!-- 禁止操作 -->
        <div v-show="tab === 'blocked'" class="panel">
          <div class="panel-head">
            <b>禁止的操作</b>
            <span class="muted">运行前静态扫描代码，命中即拦截（防误写/误删）</span>
          </div>
          <div class="section-label">内置规则</div>
          <div class="ops-list">
            <label v-for="op in catalog.blocked_ops" :key="op.id" class="op-row"
                   :class="{ on: cfg.blocked_ops.includes(op.id) }">
              <input type="checkbox" :checked="cfg.blocked_ops.includes(op.id)" @change="toggleOp(op.id, $event)" />
              <span class="op-switch"></span>
              <span class="op-name">{{ op.label }}</span>
              <span class="op-note">{{ op.note }}</span>
            </label>
          </div>

          <div class="custom-block">
            <div class="custom-title">自定义禁止的模块 <span class="muted">import 这些模块时拦截（如 os、pickle）</span></div>
            <div class="custom-pkg">
              <input v-model="newImport" placeholder="模块名，如 os 或 os.path" @keyup.enter="addImport" />
              <button class="ghost small" @click="addImport">+ 添加</button>
            </div>
            <div v-if="availableImportSuggestions.length" class="suggest-row">
              <span class="suggest-label">常用：</span>
              <button v-for="s in availableImportSuggestions" :key="s" class="suggest-chip" @click="addImportValue(s)">{{ s }}</button>
            </div>
            <div v-if="cfg.blocked_imports.length" class="custom-pkg-list">
              <span v-for="p in cfg.blocked_imports" :key="p" class="pkg-chip danger">
                {{ p }} <button class="chip-x" @click="removeImport(p)" title="移除">×</button>
              </span>
            </div>
          </div>

          <div class="custom-block">
            <div class="custom-title">自定义禁止的调用 <span class="muted">调用这些函数/方法时拦截（如 eval、os.system）</span></div>
            <div class="custom-pkg">
              <input v-model="newCall" placeholder="函数名，如 eval 或 os.system" @keyup.enter="addCall" />
              <button class="ghost small" @click="addCall">+ 添加</button>
            </div>
            <div v-if="availableCallSuggestions.length" class="suggest-row">
              <span class="suggest-label">常用：</span>
              <button v-for="s in availableCallSuggestions" :key="s" class="suggest-chip" @click="addCallValue(s)">{{ s }}</button>
            </div>
            <div v-if="cfg.blocked_calls.length" class="custom-pkg-list">
              <span v-for="p in cfg.blocked_calls" :key="p" class="pkg-chip danger">
                {{ p }} <button class="chip-x" @click="removeCall(p)" title="移除">×</button>
              </span>
            </div>
          </div>
        </div>

        <!-- 运行参数 -->
        <div v-show="tab === 'runtime'" class="panel">
          <div class="panel-head">
            <b>运行参数</b>
            <span class="muted">超时保护与输出上限</span>
          </div>
          <div class="form-grid">
            <div class="field rt-field">
              <label><Timer :size="14" /> 超时（秒）</label>
              <input v-model.number="cfg.timeout_sec" type="number" min="1" max="120" @change="dirty = true" />
              <span class="field-hint">超过此时长自动终止解析进程（防死循环），1–120</span>
            </div>
            <div class="field rt-field">
              <label><FileText :size="14" /> 输出上限（字符）</label>
              <input v-model.number="cfg.max_output_chars" type="number" min="1000" step="1000" @change="dirty = true" />
              <span class="field-hint">解析文本超过则截断，1000–2000000</span>
            </div>
          </div>
        </div>
      </div>

      <div class="save-bar">
        <span v-if="dirty" class="dirty-tip">● 有未保存的修改</span>
        <span v-else class="saved-tip">✓ 全部已保存</span>
        <div class="spacer"></div>
        <button class="ghost" @click="load" :disabled="saving || !dirty">放弃修改</button>
        <button class="primary" @click="save" :disabled="saving || !dirty">{{ saving ? '保存中…' : '保存设置' }}</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ShieldCheck, Package, Ban, SlidersHorizontal, Timer, FileText } from 'lucide-vue-next'
import { get, put, toast } from '../api'

const DEFAULT_CFG = {
  allowed_packages: ['re', 'math', 'json', 'csv', 'io', 'collections', 'datetime', 'string', 'itertools', 'functools', 'statistics', 'decimal', 'pypdf', 'docx', 'openpyxl'],
  blocked_ops: ['file_write', 'file_delete', 'network', 'subprocess'],
  blocked_imports: [],
  blocked_calls: [],
  timeout_sec: 12,
  max_output_chars: 200000,
}
const cfg = ref({ ...DEFAULT_CFG })
const catalog = ref({ packages: [], blocked_ops: [], blocked_import_suggestions: [], blocked_call_suggestions: [] })
const scope = ref('')
const tab = ref('packages')
const dirty = ref(false)
const saving = ref(false)
const newPkg = ref('')
const newImport = ref('')
const newCall = ref('')

const CATALOG_NAMES = computed(() => new Set(catalog.value.packages.map(p => p.name)))
const customPackages = computed(() => cfg.value.allowed_packages.filter(p => !CATALOG_NAMES.value.has(p)))
const blockedCount = computed(() =>
  cfg.value.blocked_ops.length + cfg.value.blocked_imports.length + cfg.value.blocked_calls.length
)
const availableImportSuggestions = computed(() =>
  (catalog.value.blocked_import_suggestions || []).filter(s => !cfg.value.blocked_imports.includes(s))
)
const availableCallSuggestions = computed(() =>
  (catalog.value.blocked_call_suggestions || []).filter(s => !cfg.value.blocked_calls.includes(s))
)

// 把 label 拆成简短说明：括号内容优先，其次空格后的中文，最后兜底用 note
function pkgDesc(p) {
  const label = p.label || p.name
  const m = label.match(/（(.+?)）|\((.+?)\)/)
  if (m) return m[1] || m[2]
  const sp = label.indexOf(' ')
  if (sp > -1) return label.slice(sp + 1)
  return p.note || ''
}

async function load() {
  try {
    const r = await get('/api/admin/sandbox/config')
    scope.value = r.scope || 'global'
    cfg.value = { ...DEFAULT_CFG, ...(r.config || {}) }
    catalog.value = r.catalog || { packages: [], blocked_ops: [], blocked_import_suggestions: [], blocked_call_suggestions: [] }
    dirty.value = false
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  }
}
onMounted(load)

function togglePkg(name, e) {
  const set = new Set(cfg.value.allowed_packages)
  if (e.target.checked) set.add(name); else set.delete(name)
  cfg.value.allowed_packages = [...set]
  dirty.value = true
}
function addPkg() {
  const name = newPkg.value.trim()
  if (!name) return
  if (cfg.value.allowed_packages.includes(name)) { toast('该包已在列表中', 'error'); return }
  cfg.value.allowed_packages = [...cfg.value.allowed_packages, name]
  newPkg.value = ''
  dirty.value = true
}
function removePkg(name) {
  cfg.value.allowed_packages = cfg.value.allowed_packages.filter(p => p !== name)
  dirty.value = true
}
function toggleOp(id, e) {
  const set = new Set(cfg.value.blocked_ops)
  if (e.target.checked) set.add(id); else set.delete(id)
  cfg.value.blocked_ops = [...set]
  dirty.value = true
}

function addImportValue(name) {
  const v = (name || '').trim()
  if (!v) return
  if (cfg.value.blocked_imports.includes(v)) { toast('该模块已在禁止列表', 'error'); return }
  cfg.value.blocked_imports = [...cfg.value.blocked_imports, v]
  dirty.value = true
}
function addImport() { addImportValue(newImport.value); newImport.value = '' }
function removeImport(name) {
  cfg.value.blocked_imports = cfg.value.blocked_imports.filter(p => p !== name)
  dirty.value = true
}
function addCallValue(name) {
  const v = (name || '').trim()
  if (!v) return
  if (cfg.value.blocked_calls.includes(v)) { toast('该调用已在禁止列表', 'error'); return }
  cfg.value.blocked_calls = [...cfg.value.blocked_calls, v]
  dirty.value = true
}
function addCall() { addCallValue(newCall.value); newCall.value = '' }
function removeCall(name) {
  cfg.value.blocked_calls = cfg.value.blocked_calls.filter(p => p !== name)
  dirty.value = true
}

async function save() {
  saving.value = true
  try {
    const r = await put('/api/admin/sandbox/config', {
      allowed_packages: cfg.value.allowed_packages,
      blocked_ops: cfg.value.blocked_ops,
      blocked_imports: cfg.value.blocked_imports,
      blocked_calls: cfg.value.blocked_calls,
      timeout_sec: Number(cfg.value.timeout_sec),
      max_output_chars: Number(cfg.value.max_output_chars),
    })
    cfg.value = { ...DEFAULT_CFG, ...r }
    dirty.value = false
    toast('沙箱配置已保存', 'success')
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.sandbox-wrap { width: 100%; }
.sandbox-card { padding: 0; overflow: hidden; box-shadow: 0 2px 18px rgba(30,36,51,.05); }

/* 头部 */
.sc-head { display: flex; align-items: flex-start; gap: 14px; padding: 24px 26px 20px; background: linear-gradient(120deg, #f7f6ff 0%, #f4f5ff 48%, #fafbff 100%); border-bottom: 1px solid var(--line); position: relative; overflow: hidden; }
.sc-head::before { content: ''; position: absolute; right: -40px; top: -60px; width: 180px; height: 180px; border-radius: 50%; background: radial-gradient(circle, rgba(124,110,240,.10), transparent 70%); pointer-events: none; }
.hicon { flex: 0 0 auto; width: 42px; height: 42px; border-radius: 12px; display: inline-flex; align-items: center; justify-content: center; background: linear-gradient(135deg, #6d5ef0, #8b7bf5); color: #fff; box-shadow: 0 5px 14px rgba(109,94,240,.28); }
.sc-head-text { min-width: 0; position: relative; }
.sc-head h3 { margin: 2px 0 0; font-size: 17px; font-weight: 700; display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.global-tag { display: inline-flex; align-items: center; font-size: 10.5px; font-weight: 600; color: var(--primary); background: var(--primary-soft); border: 1px solid var(--primary-2); border-radius: 20px; padding: 2px 9px; letter-spacing: .3px; }
.sc-head p { margin: 8px 0 0; font-size: 12.5px; color: var(--text-2); line-height: 1.65; max-width: 760px; }

/* 子菜单：分段控制器 */
.sub-tabs { display: inline-flex; gap: 4px; margin: 20px 26px 0; padding: 4px; background: var(--bg-2); border: 1px solid var(--line); border-radius: 11px; flex-wrap: wrap; }
.sub-tabs button { display: inline-flex; align-items: center; gap: 7px; border: 1px solid transparent; background: transparent; padding: 8px 15px; border-radius: 8px; font-size: 13px; color: var(--text-2); cursor: pointer; white-space: nowrap; transition: all .15s; }
.sub-tabs button:hover { color: var(--primary); }
.sub-tabs button.active { background: #fff; border-color: var(--line); color: var(--primary); font-weight: 600; box-shadow: 0 2px 8px rgba(30,36,51,.07); }
.tab-badge { display: inline-flex; align-items: center; justify-content: center; min-width: 18px; height: 18px; padding: 0 5px; border-radius: 9px; background: var(--bg-2); color: var(--text-2); font-size: 11px; font-weight: 600; }
.sub-tabs button.active .tab-badge { background: var(--primary); color: #fff; }

/* 内容 */
.sc-body { padding: 22px 26px 26px; min-height: 300px; }
.panel-head { margin-bottom: 18px; padding-left: 12px; border-left: 3px solid var(--primary); }
.panel-head b { display: block; font-size: 14px; margin-bottom: 4px; }
.panel-head .muted { font-size: 12px; }
.section-label { font-size: 12px; font-weight: 600; color: var(--text-2); margin-bottom: 10px; display: flex; align-items: center; gap: 6px; }
.section-label::before { content: ''; width: 5px; height: 5px; border-radius: 50%; background: var(--primary); }

/* 包白名单：开关列表，等宽包名 + 省略说明，绝不竖排 */
.pkg-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 8px; }
.pkg-item { display: flex; align-items: center; gap: 10px; min-width: 0; padding: 9px 12px; border: 1px solid var(--line); border-radius: 9px; background: #fff; cursor: pointer; transition: all .15s; }
.pkg-item:hover { border-color: var(--primary-2); background: #fafaff; }
.pkg-item.on { border-color: var(--primary-2); background: var(--primary-soft); }
.pkg-item input { position: absolute; opacity: 0; width: 0; height: 0; }
.pkg-switch { flex: 0 0 auto; width: 30px; height: 17px; border-radius: 9px; background: #cbd2e0; position: relative; transition: background .18s; }
.pkg-switch::after { content: ''; position: absolute; top: 2px; left: 2px; width: 13px; height: 13px; border-radius: 50%; background: #fff; transition: transform .18s; box-shadow: 0 1px 2px rgba(0,0,0,.18); }
.pkg-item.on .pkg-switch { background: var(--primary); }
.pkg-item.on .pkg-switch::after { transform: translateX(13px); }
.pkg-name { flex: 0 0 auto; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12.5px; font-weight: 600; color: var(--text); white-space: nowrap; }
.pkg-desc { flex: 0 1 auto; min-width: 0; font-size: 11.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

/* 自定义包 / chip */
.custom-pkg { display: flex; gap: 8px; margin-top: 16px; }
.custom-pkg input { flex: 1; }
.custom-pkg-list { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.pkg-chip { display: inline-flex; align-items: center; gap: 5px; padding: 4px 9px; border: 1px solid var(--primary-2); border-radius: 12px; font-size: 12px; color: var(--primary); background: var(--primary-soft); }
.pkg-chip.danger { border-color: #e8a3a0; color: #c0392b; background: rgba(217,83,79,.08); }
.chip-x { border: none; background: transparent; color: inherit; cursor: pointer; font-size: 15px; line-height: 1; padding: 0 1px; opacity: .7; }
.chip-x:hover { opacity: 1; }

/* 禁止操作：开关列表，等宽名称 + 省略说明，绝不竖排 */
.ops-list { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 8px; }
.op-row { display: flex; align-items: center; gap: 10px; min-width: 0; padding: 9px 12px; border: 1px solid var(--line); border-radius: 9px; cursor: pointer; background: #fff; transition: all .15s; }
.op-row:hover { border-color: #e8a3a0; background: #fffafa; }
.op-row.on { border-color: #e8a3a0; background: rgba(217,83,79,.06); }
.op-row input { position: absolute; opacity: 0; width: 0; height: 0; }
.op-switch { flex: 0 0 auto; width: 30px; height: 17px; border-radius: 9px; background: #cbd2e0; position: relative; transition: background .18s; }
.op-switch::after { content: ''; position: absolute; top: 2px; left: 2px; width: 13px; height: 13px; border-radius: 50%; background: #fff; transition: transform .18s; box-shadow: 0 1px 2px rgba(0,0,0,.18); }
.op-row.on .op-switch { background: #d9534f; }
.op-row.on .op-switch::after { transform: translateX(13px); }
.op-name { flex: 0 0 auto; font-size: 13px; font-weight: 600; color: var(--text); white-space: nowrap; }
.op-note { flex: 1 1 auto; min-width: 0; font-size: 11.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

/* 自定义禁止块 */
.custom-block { margin-top: 20px; padding-top: 18px; border-top: 1px dashed var(--line); }
.custom-title { font-size: 13px; font-weight: 600; margin-bottom: 10px; }
.custom-title .muted { font-weight: 400; margin-left: 6px; font-size: 12px; }
.suggest-row { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 10px; }
.suggest-label { font-size: 12px; color: var(--muted); }
.suggest-chip { border: 1px solid var(--line); background: #fff; color: var(--text-2); border-radius: 12px; padding: 3px 10px; font-size: 11.5px; cursor: pointer; font-family: monospace; transition: all .15s; }
.suggest-chip:hover { border-color: var(--primary-2); color: var(--primary); }
.suggest-chip.on { border-color: #e8a3a0; color: #c0392b; background: rgba(217,83,79,.08); }

/* 运行参数 */
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; max-width: 620px; }
.rt-field { border: 1px solid var(--line); border-radius: 12px; padding: 16px 18px; background: #fff; transition: border-color .15s, box-shadow .15s; }
.rt-field:hover { border-color: var(--primary-2); box-shadow: 0 3px 12px rgba(30,36,51,.05); }
.rt-field label { display: flex; align-items: center; gap: 7px; margin-bottom: 10px; font-weight: 600; font-size: 13px; }
.rt-field label svg { color: var(--primary); }
.field-hint { display: block; margin-top: 9px; font-size: 11.5px; color: var(--muted); line-height: 1.5; }

/* 保存栏 */
.save-bar { display: flex; align-items: center; gap: 10px; padding: 14px 26px; border-top: 1px solid var(--line); background: linear-gradient(180deg, #fafbff, #f6f7fb); }
.save-bar .spacer { flex: 1; }
.dirty-tip { font-size: 12px; color: #e0a800; }
.saved-tip { font-size: 12px; color: var(--muted); }
@media (max-width: 620px) { .pkg-grid, .ops-list { grid-template-columns: 1fr; } .form-grid { grid-template-columns: 1fr; } }
</style>
