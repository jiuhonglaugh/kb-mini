<template>
  <div class="settings-page">
    <div class="page-head">
      <h1 class="head-title"><SettingsIcon :size="23" /> 系统设置 <span class="scope-pill personal" title="接口响应 scope=personal：按账号独立保存，不影响其他用户">作用域：个人 · 仅当前账号生效</span></h1>
      <p class="t2">检索与切块参数（切块器、切块大小、Top-K、阈值、混合检索、重排序开关、自定义切块插件），各用户配置独立保存；没在这里改过的项跟随「系统参数」与 <code>.env</code> 默认值。管理员可在本页顶部「系统参数」里调整全局运行参数（保存后立即生效）。</p>
    </div>

    <div class="moved-note card">
      <span>🧠 向量化 / 问答 / 重排序接口已统一移到「模型接口」页（含个人与团队接口）：</span>
      <router-link to="/profiles" class="more-link">前往模型接口 →</router-link>
    </div>

    <div v-if="loading" class="card">加载中…</div>
    <template v-else>
      <!-- 系统参数（仅管理员可见，全局热生效） -->
      <SystemConfigPanel v-if="isAdmin" class="panel-gap" />

      <!-- 检索与切块 -->
      <div class="tab-panel">
        <div class="settings-columns">
          <div class="col-left">
            <div class="card fold-card">
              <div class="fold-head"><h3>🔧 检索与切块</h3></div>
              <div class="fold-body">
                <div class="form-grid">
                  <div class="field full">
                    <label>切块器（按文档格式自动选择，或手动指定）</label>
                    <select v-model="form.chunker">
                      <option value="auto">🤖 自动（按格式：md→章节 / pdf·docx→段落 / txt→通用）</option>
                      <option v-for="c in chunkerList" :key="c.id" :value="c.id">
                        {{ c.builtin ? '🔧' : '🧩' }} {{ c.name }}<template v-if="!c.builtin">（自定义）</template>
                      </option>
                    </select>
                    <span v-if="chunkerDesc" class="field-hint">{{ chunkerDesc }}</span>
                  </div>
                  <div class="field"><label>切块大小（字符）</label><input v-model.number="form.chunk_size" type="number" min="50" /></div>
                  <div class="field"><label>切块重叠（字符）</label><input v-model.number="form.chunk_overlap" type="number" min="0" /></div>
                  <div class="field"><label>默认 Top-K <span v-if="cfgSrc.top_k" class="src-badge" :class="cfgSrc.top_k" :title="srcTitle(cfgSrc.top_k)">{{ srcText(cfgSrc.top_k) }}</span></label><input v-model.number="form.default_top_k" type="number" min="1" max="50" /></div>
                  <div class="field"><label>相似度阈值 <span v-if="cfgSrc.threshold" class="src-badge" :class="cfgSrc.threshold" :title="srcTitle(cfgSrc.threshold)">{{ srcText(cfgSrc.threshold) }}</span></label><input v-model.number="form.default_threshold" type="number" min="0" max="1" step="0.05" /></div>
                  <div class="field full"><label class="toggle"><input v-model="form.enable_hybrid" type="checkbox" /> 启用混合检索（向量 + 关键词 BM25）<span v-if="cfgSrc.hybrid" class="src-badge" :class="cfgSrc.hybrid" :title="srcTitle(cfgSrc.hybrid)">{{ srcText(cfgSrc.hybrid) }}</span></label></div>
                  <div class="field full">
                    <label class="toggle"><input v-model="form.rerank_enabled" type="checkbox" /> 启用重排序（配置重排序接口后生效）<span v-if="cfgSrc.rerank" class="src-badge" :class="cfgSrc.rerank" :title="srcTitle(cfgSrc.rerank)">{{ srcText(cfgSrc.rerank) }}</span></label>
                    <span class="field-hint">开启后，检索与问答会先用向量/关键词粗排召回候选，再用重排序接口精排；未配置接口或调用失败时自动回退粗排，不影响结果。</span>
                  </div>
                </div>

                <div class="plugin-box">
                  <div class="plugin-head">
                    <b>🧩 自定义切块插件</b>
                    <button class="ghost small" @click="showPluginForm = !showPluginForm">{{ showPluginForm ? '收起' : '+ 添加插件' }}</button>
                  </div>
                  <div v-if="customChunkers.length" class="plugin-list">
                    <div v-for="c in customChunkers" :key="c.id" class="plugin-item">
                      <div class="plugin-item-main">
                        <span class="plugin-name">{{ c.name }}</span>
                        <span class="plugin-rule">{{ c.rule === 'regex' ? '正则' : '分隔符' }}</span>
                        <code class="plugin-value">{{ c.value }}</code>
                      </div>
                      <button class="danger-text small" @click="removePlugin(c)">删除</button>
                    </div>
                  </div>
                  <div v-else class="field-hint">还没有自定义插件。可添加"正则/分隔符"规则，或由开发者在后端 chunker_plugins/ 目录放 .py 文件扩展。</div>
                  <div v-if="showPluginForm" class="plugin-form">
                    <div class="field"><label>插件名称</label><input v-model="pluginForm.name" placeholder="例如：按二级标题切块" /></div>
                    <div class="field"><label>规则类型</label><select v-model="pluginForm.rule"><option value="regex">正则表达式</option><option value="delimiter">普通分隔符</option></select></div>
                    <div class="field full"><label>{{ pluginForm.rule === 'regex' ? '正则表达式（匹配处切分）' : '分隔符字符串' }}</label><input v-model="pluginForm.value" :placeholder="pluginForm.rule === 'regex' ? '例如：\\n##\\s' : '例如：---'" /></div>
                    <div class="field full"><label>适用格式后缀（可选，逗号分隔，如 .md,.txt）</label><input v-model="pluginForm.formats" placeholder="留空则仅手动选择时生效" /></div>
                    <div class="plugin-form-actions">
                      <button class="ghost small" @click="showPluginForm = false">取消</button>
                      <button class="primary small" @click="addPlugin" :disabled="pluginSaving">{{ pluginSaving ? '保存中…' : '保存插件' }}</button>
                    </div>
                  </div>
                </div>
              </div>
              <div class="save-bar">
                <button class="ghost" @click="load">放弃修改</button>
                <button class="primary" @click="save" :disabled="saving">{{ saving ? '保存中…' : '保存设置' }}</button>
              </div>
            </div>
          </div>

          <div class="col-right">
            <div class="card preview-card">
              <div class="section-title"><h3>🖥 配置预览</h3></div>
              <div class="preview-block">
                <h4>📝 切块测试文本</h4>
                <div class="row" style="gap:8px; flex-wrap:wrap; margin-bottom:8px">
                  <select v-model="previewKbId" @change="onPreviewKbChange" style="flex:1; min-width:120px">
                    <option value="">选择知识库加载文档（可选）</option>
                    <option v-for="k in myKbs" :key="k.id" :value="k.id">{{ k.name }}</option>
                  </select>
                  <select v-model="previewDocId" @change="onPreviewDocChange" v-if="previewKbId" style="flex:1; min-width:120px">
                    <option value="">选择文档…</option>
                    <option v-for="d in previewDocs" :key="d.id" :value="d.id">{{ d.filename }}</option>
                  </select>
                </div>
                <textarea v-model="previewText" rows="7" class="preview-textarea" placeholder="输入或加载一段文本，预览按当前切块配置切分的结果"></textarea>
                <div class="row" style="gap:10px; margin-top:10px; flex-wrap:wrap">
                  <label class="inline-label">切块器
                    <select v-model="previewChunker" style="max-width:200px">
                      <option value="auto">🤖 自动（按格式）</option>
                      <option v-for="c in chunkerList" :key="c.id" :value="c.id">{{ c.builtin ? '🔧' : '🧩' }} {{ c.name }}</option>
                    </select>
                  </label>
                  <label class="inline-label">块大小 <input v-model.number="previewChunkSize" type="number" min="50" style="width:80px" /></label>
                  <label class="inline-label">重叠 <input v-model.number="previewChunkOverlap" type="number" min="0" style="width:70px" /></label>
                  <label class="inline-label toggle-inline"><input v-model="previewRemoveBlank" type="checkbox" /> 去除空行</label>
                  <button @click="previewChunks" :disabled="chunkPreviewing">{{ chunkPreviewing ? '切块中…' : '✂ 预览切块' }}</button>
                </div>
                <div class="hint" style="margin-top:8px">默认按左侧配置；加载文档后自动按后缀选切块器（md→章节）。可手动切换做对比，不保存。</div>
                <div v-if="chunkUsed" class="used-chunker">本次使用切块器：<b>{{ chunkerName(chunkUsed) }}</b></div>
              </div>
              <div class="preview-block no-border" v-if="chunkResults.length">
                <h4>🧩 切块结果（{{ chunkResults.length }} 块）</h4>
                <div v-for="(c, i) in chunkResults" :key="i" class="chunk-preview-item">
                  <div class="row"><b>#{{ i + 1 }}</b><div class="spacer"></div><span class="muted">{{ c.length }} 字符</span></div>
                  <pre>{{ c }}</pre>
                </div>
              </div>
              <div v-else class="empty-line">点击「预览切块」查看切分结果。</div>
            </div>
          </div>
        </div>
      </div>

    </template>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onActivated } from 'vue'
import { Settings as SettingsIcon } from 'lucide-vue-next'
import { get, post, del, put, toast } from '../api'
import { authState } from '../store'
import SystemConfigPanel from '../components/SystemConfigPanel.vue'

const isAdmin = computed(() => Boolean(authState.user?.is_admin))
// 四项检索默认值的当前来源（personal=个人设置 / sysconfig=系统参数 / system=.env 默认）
const cfgSrc = ref({})
const SRC_TEXT = { personal: '个人设置', sysconfig: '系统参数', system: '.env 默认' }
const SRC_TITLE = {
  personal: '这一项你保存过个人值，优先于系统参数与 .env 默认',
  sysconfig: '你没有单独设置过，当前值来自管理员在「系统参数」里改的全局值',
  system: '你没有单独设置过，当前值就是 .env / 环境变量默认值',
}
function srcText(s) { return SRC_TEXT[s] || s || '' }
function srcTitle(s) { return SRC_TITLE[s] || '' }

const form = ref({})
const loading = ref(true)
const saving = ref(false)

// 切块预览
const myKbs = ref([])
const previewKbId = ref('')
const previewDocs = ref([])
const previewDocId = ref('')
const previewText = ref('KB Mini 是一个轻量级知识库系统，支持文档上传、向量化检索与智能问答。\n用户可以把 PDF、Word、Markdown、TXT 等资料导入知识库，系统会自动切块并向量化存储。\n检索时采用向量相似度与关键词 BM25 混合的方式，提升召回效果。\n问答功能基于 OpenAI 兼容接口，仅根据检索到的资料作答，并标注引用来源。\n切块大小与重叠会影响检索粒度，可在左侧配置后于此处预览效果。')
const previewChunkSize = ref(500)
const previewChunkOverlap = ref(80)
const previewChunker = ref('auto')
const previewRemoveBlank = ref(false)
const chunkPreviewing = ref(false)
const chunkResults = ref([])
const chunkUsed = ref('')
const previewFilename = ref('')

const chunkerList = ref([])
const showPluginForm = ref(false)
const pluginSaving = ref(false)
const pluginForm = ref({ name: '', rule: 'regex', value: '', formats: '' })

const customChunkers = computed(() => chunkerList.value.filter(c => !c.builtin))
const chunkerDesc = computed(() => {
  const c = chunkerList.value.find(x => x.id === (form.value.chunker || 'auto'))
  return c ? c.description : ''
})
function chunkerName(id) {
  if (!id || id === 'auto') return '自动（按格式）'
  const c = chunkerList.value.find(x => x.id === id)
  return c ? c.name : id
}

async function load() {
  loading.value = true
  try {
    form.value = await get('/api/admin/settings')
    previewChunkSize.value = form.value.chunk_size
    previewChunkOverlap.value = form.value.chunk_overlap
    await loadChunkers()
    await loadMyKbs()
    await loadCfgSources()
  } finally { loading.value = false }
}
onMounted(load)

async function loadCfgSources() {
  try {
    const c = await get('/api/config')
    cfgSrc.value = c.defaults_source || {}
  } catch { cfgSrc.value = {} }
}

async function loadMyKbs() {
  try { myKbs.value = await get('/api/my-kbs') } catch { myKbs.value = [] }
}
// keep-alive 缓存：切回设置页时刷新联动数字（其它页重建索引后需重建数会变化），
// 但不覆盖 form 表单，避免丢失用户尚未保存的修改。
onActivated(async () => {
  if (!myKbs.value.length) await loadMyKbs()
})

async function onPreviewKbChange() {
  previewDocId.value = ''
  previewDocs.value = []
  if (previewKbId.value) {
    try { previewDocs.value = await get(`/api/kbs/${previewKbId.value}/document-list`) } catch { previewDocs.value = [] }
  }
}
async function onPreviewDocChange() {
  if (!previewDocId.value) return
  try {
    const d = await get(`/api/documents/${previewDocId.value}/text`)
    previewText.value = d.text
    previewFilename.value = d.filename || ''
    previewChunker.value = 'auto'
    toast(`已加载文档：${d.filename}${d.truncated ? '（已截断）' : ''}`, 'success')
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  }
}
async function loadChunkers() {
  try {
    const r = await get('/api/chunkers')
    chunkerList.value = r.chunkers || []
  } catch { chunkerList.value = [] }
}

async function addPlugin() {
  if (!pluginForm.value.name.trim()) { toast('请填写插件名称', 'error'); return }
  if (!pluginForm.value.value.trim()) { toast('请填写切分规则', 'error'); return }
  pluginSaving.value = true
  try {
    const formats = pluginForm.value.formats.split(',').map(s => s.trim()).filter(Boolean)
    const r = await post('/api/chunkers/plugins', {
      name: pluginForm.value.name, rule: pluginForm.value.rule,
      value: pluginForm.value.value, formats,
    })
    chunkerList.value = r.chunkers || []
    pluginForm.value = { name: '', rule: 'regex', value: '', formats: '' }
    showPluginForm.value = false
    toast('自定义插件已添加', 'success')
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally { pluginSaving.value = false }
}

async function removePlugin(c) {
  try {
    const r = await del('/api/chunkers/plugins/' + encodeURIComponent(c.id))
    chunkerList.value = r.chunkers || []
    toast('插件已删除', 'success')
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  }
}

async function previewChunks() {
  chunkPreviewing.value = true
  try {
    const r = await post('/api/chunk-preview', {
      text: previewText.value, chunk_size: previewChunkSize.value, chunk_overlap: previewChunkOverlap.value,
      chunker: previewChunker.value, filename: previewFilename.value,
      remove_blank_lines: previewRemoveBlank.value,
    })
    chunkResults.value = r.chunks || []
    chunkUsed.value = r.chunker || ''
    toast(`已切分为 ${r.count} 块`, 'success')
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally { chunkPreviewing.value = false }
}

async function save() {
  saving.value = true
  try {
    // 只提交本页编辑的字段：接口地址 / 密钥 / 批大小等在「模型接口」与「系统参数」里管，
    // 整包回传会把当时的全部默认值冻结成个人覆盖（之后系统参数调整就不生效了）。
    const f = form.value
    const patch = {
      chunker: f.chunker, chunk_size: f.chunk_size, chunk_overlap: f.chunk_overlap,
      default_top_k: f.default_top_k, default_threshold: f.default_threshold,
      enable_hybrid: f.enable_hybrid, rerank_enabled: f.rerank_enabled,
    }
    form.value = await put('/api/admin/settings', patch)
    previewChunkSize.value = form.value.chunk_size
    previewChunkOverlap.value = form.value.chunk_overlap
    await loadChunkers()
    await loadCfgSources()
    toast('检索与切块设置已保存', 'success')
  } finally { saving.value = false }
}
</script>

<style scoped>
.panel-gap { margin-bottom: 16px; }
.src-badge { margin-left: 5px; font-size: 10.5px; font-weight: 600; padding: 1px 7px; border-radius: 20px; vertical-align: middle; }
.src-badge.personal { color: #14875a; background: #e6f7ee; }
.src-badge.sysconfig { color: var(--primary); background: var(--primary-soft); }
.src-badge.system { color: #6b7385; background: #f0f1f5; }
.moved-note { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 11px 15px; margin-bottom: 14px; font-size: 13px; color: var(--text-2); background: linear-gradient(135deg, #f5f2ff, #fbf8ff); border: 1px solid #e3dbff; border-radius: 10px; }
.more-link { color: var(--primary); font-weight: 600; text-decoration: none; }
.more-link:hover { text-decoration: underline; }

.settings-page { height: 100%; min-height: 0; display: flex; flex-direction: column; }
.page-head { margin-bottom: 14px; flex-shrink: 0; }
.page-head h1 { font-size: 23px; font-weight: 750; display: flex; align-items: center; gap: 9px; }
.head-title svg { color: var(--primary); }
.tabs { display: flex; gap: 6px; margin-bottom: 16px; border-bottom: 1px solid var(--line); flex-shrink: 0; flex-wrap: nowrap; overflow-x: auto; -webkit-overflow-scrolling: touch; }
.tabs button { border: none; background: transparent; padding: 10px 16px; font-size: 14px; cursor: pointer; color: var(--muted); border-bottom: 2px solid transparent; margin-bottom: -1px; white-space: nowrap; }
.tabs button.active { color: var(--primary); font-weight: 700; border-bottom-color: var(--primary); }
.tab-panel { flex: 1; min-height: 0; overflow-y: auto; }
.settings-columns { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); gap: 20px; }
.col-left, .col-right { min-width: 0; }
.fold-head { display: flex; justify-content: space-between; align-items: center; }
.fold-head h3 { font-size: 16px; }
.fold-body { margin-top: 18px; }
.section-title { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
.section-title h3 { font-size: 16px; }
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.field.full { grid-column: 1 / -1; }
.field label { display: block; margin-bottom: 6px; }
.toggle { display: flex; align-items: center; gap: 8px; cursor: pointer; }
.toggle input { width: 16px; }
.field-hint { display: block; color: var(--muted); font-size: 12px; margin-top: 5px; line-height: 1.5; }
.warn-text { color: var(--warn); background: #fef6e7; border: 1px solid #fde3a7; border-radius: 9px; padding: 10px 12px; margin-bottom: 16px; font-size: 13px; }
.save-bar { display: flex; justify-content: flex-end; gap: 10px; margin: 18px 0; }
.preview-block { margin-bottom: 22px; padding-bottom: 18px; border-bottom: 1px solid var(--line); }
.preview-block.no-border { border-bottom: none; margin-bottom: 8px; }
.preview-block h4 { font-size: 14px; margin-bottom: 12px; }
.preview-textarea { width: 100%; font-family: inherit; }
.inline-label { display: flex; align-items: center; gap: 6px; font-size: 12px; }
.toggle-inline { cursor: pointer; white-space: nowrap; }
.toggle-inline input { width: 15px; height: 15px; accent-color: var(--primary); }
.chunk-preview-item { padding: 10px 0; border-bottom: 1px solid var(--line-soft); }
.chunk-preview-item pre { margin-top: 6px; white-space: pre-wrap; word-break: break-word; font-size: 12px; }
.plugin-box { margin-top: 20px; padding: 14px; border: 1px dashed var(--line); border-radius: 10px; background: var(--bg-soft, #fafaff); }
.plugin-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.plugin-head b { font-size: 13px; }
button.small { padding: 4px 10px; font-size: 12px; }
.danger-text { color: var(--danger); }
.plugin-list { margin-top: 12px; display: flex; flex-direction: column; gap: 8px; }
.plugin-item { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 8px 10px; border: 1px solid var(--line); border-radius: 8px; background: #fff; }
.plugin-item-main { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; min-width: 0; }
.plugin-name { font-size: 13px; font-weight: 600; }
.plugin-rule { font-size: 11px; padding: 1px 6px; border-radius: 10px; background: var(--primary-soft); color: var(--primary); }
.plugin-value { font-size: 11px; color: var(--muted); word-break: break-all; }
.plugin-form { margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--line); display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.plugin-form .field.full { grid-column: 1 / -1; }
.plugin-form input, .plugin-form select { width: 100%; }
.plugin-form-actions { grid-column: 1 / -1; display: flex; justify-content: flex-end; gap: 8px; }
.scope-pill { margin-left: 6px; font-size: 11px; font-weight: 600; padding: 2px 9px; border-radius: 20px; letter-spacing: .2px; white-space: nowrap; }
.scope-pill.personal { color: #2f6fed; background: #eef4ff; border: 1px solid #cfe0ff; }
.used-chunker { margin-top: 8px; font-size: 12px; color: var(--primary); }
.empty-line { color: var(--muted); font-size: 13px; padding: 20px 0; }
@media (max-width: 1100px) { .settings-columns { grid-template-columns: 1fr; } }
@media (max-width: 640px) { .form-grid { grid-template-columns: 1fr; } }
</style>
