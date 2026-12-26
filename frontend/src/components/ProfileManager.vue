<template>
  <div class="pm">
    <div class="pm-head">
      <div>
        <h3>{{ headTitle }}</h3>
        <p class="t2">{{ headDesc }}</p>
      </div>
      <button v-if="!readonly" class="primary" @click="openCreate">＋ 添加接口</button>
    </div>

    <div v-if="loading" class="empty-line">加载中…</div>
    <div v-else-if="!list.length" class="card empty">
      <div class="emoji">{{ icon }}</div>
      <div>还没有接口，点击右上角「添加接口」创建吧</div>
    </div>

    <div v-else class="pm-grid" :class="{ refreshing }">
      <div v-for="p in list" :key="p.id" class="pm-card" :class="[cardCls, { default: p.is_default }]">
        <div class="pm-headrow">
          <div class="pm-icon">{{ icon }}</div>
          <div class="pm-ident">
            <span class="pm-name" :title="p.name">{{ p.name }}</span>
            <span class="pm-sub">{{ isEmb ? '向量化接口' : kindLabel }}</span>
            <div class="pm-badges">
              <span v-if="p.is_default" class="badge default">★ 默认接口</span>
              <span v-if="!isEmb && !p.enabled" class="badge off">已停用</span>
            </div>
          </div>
          <div v-if="!readonly" class="pm-tools">
            <button class="icon-btn" @click="openEdit(p)" title="编辑接口">✎</button>
            <button class="icon-btn danger" @click="removeProfile(p)" title="删除接口">🗑</button>
          </div>
        </div>
        <div class="pm-url" :title="p.base_url"><span class="globe">🌐</span><span class="txt">{{ p.base_url }}</span></div>
        <div class="pm-stats">
          <div class="pm-stat">
            <span class="k">模型</span>
            <span class="v" :title="p.model || modelPlaceholder">{{ p.model || modelPlaceholder }}</span>
          </div>
          <div v-if="isEmb" class="pm-stat">
            <span class="k">维度</span>
            <span class="v">{{ p.dimensions || '自动' }}</span>
          </div>
          <div v-else class="pm-stat">
            <span class="k">超时</span>
            <span class="v">{{ p.timeout || '—' }}s</span>
          </div>
          <div class="pm-stat">
            <span class="k">{{ isEmb ? '密钥' : '状态' }}</span>
            <span v-if="isEmb" class="v" :class="p.api_key_set ? 'ok' : 'warn'">{{ p.api_key_set ? '已配置' : '无' }}</span>
            <span v-else class="v" :class="p.enabled ? 'ok' : 'warn'">{{ p.enabled ? '启用' : '停用' }}</span>
          </div>
        </div>
        <div v-if="testResult && testResult.id === p.id" class="test-line" :class="testResult.ok ? 'ok' : 'bad'">
          <span>{{ testResult.ok ? '✓' : '✗' }}</span><span>{{ testResult.message }}</span>
        </div>
        <div class="pm-foot">
          <button v-if="!readonly && !p.is_default" class="ghost act-btn" @click="setDefault(p)">设默认</button>
          <button v-if="!readonly" class="ghost act-btn" @click="testProfile(p)" :disabled="testingId === p.id">{{ testingId === p.id ? '测试中…' : '🧪 测试' }}</button>
          <span class="spacer"></span>
        </div>
      </div>
    </div>

    <!-- 新增 / 编辑弹窗 -->
    <div v-if="modal" class="modal-mask" @click.self="closeModal">
      <div class="modal">
        <div class="modal-head">
          <h3>{{ editing ? '编辑' : '添加' }}{{ kindLabel }}</h3>
          <button class="ghost small" @click="closeModal">✕</button>
        </div>
        <div class="modal-body">
          <div class="field">
            <label>名称</label>
            <input v-model="draft.name" placeholder="例如：本地 m3e / 通义千问" />
          </div>
          <div class="field full">
            <label>接口地址（{{ isRerank ? '指向 /rerank 或服务根地址' : 'OpenAI 兼容，指向 /v1' }}）</label>
            <div class="input-with-btn">
              <input v-model="draft.base_url" placeholder="http://192.168.1.111:8000/v1" />
              <button type="button" class="ghost" @click="fetchModels" :disabled="fetching">{{ fetching ? '获取中…' : '获取模型' }}</button>
            </div>
          </div>
          <div class="field">
            <label>模型名称</label>
            <div ref="pickerEl" class="model-picker" :class="{ open: modelOpen }">
              <input
                v-model="draft.model"
                :placeholder="isEmb ? '留空自动探测' : (isRerank ? '例如 bge-reranker-v2-m3（部分服务可留空）' : '例如 qwen-plus')"
                autocomplete="off"
                @focus="onModelFocus"
                @input="onModelInput"
                @keydown.down.prevent="moveModelSel(1)"
                @keydown.up.prevent="moveModelSel(-1)"
                @keydown.enter.prevent="onModelEnter"
                @keydown.esc="modelOpen = false"
              />
              <button v-if="models.length" type="button" class="model-caret" :title="modelOpen ? '收起模型列表' : '展开已获取的模型'" @click="toggleModelList">
                <span class="caret">▾</span>
              </button>
              <div v-if="modelOpen && filteredModels.length" class="model-dropdown">
                <div class="model-drop-head">
                  <span>{{ noModelMatch ? '无匹配 · 显示全部' : `已获取 ${models.length} 个模型` }}</span>
                  <span v-if="models.length > 1" class="model-drop-tip">↑↓ 选择 · Enter 填入</span>
                </div>
                <div class="model-drop-list">
                  <button v-for="(m, i) in filteredModels" :key="m" type="button" class="model-option"
                    :class="{ active: i === modelActive, chosen: draft.model === m }"
                    @mousedown.prevent="pickModel(m)" @mouseenter="modelActive = i">
                    <span class="model-dot"></span>
                    <span class="model-name" :title="m">{{ m }}</span>
                    <span v-if="draft.model === m" class="model-check">✓</span>
                  </button>
                </div>
              </div>
            </div>
          </div>
          <div v-if="isEmb" class="field">
            <label>向量维度</label>
            <input v-model.number="draft.dimensions" type="number" min="0" placeholder="0 = 自动探测" />
          </div>
          <div class="field full">
            <label>API Key（{{ editing ? '留空保持不变' : '无认证可留空' }}）</label>
            <input v-model="draft.api_key" type="password" :placeholder="editing && draft.api_key_set ? '已配置，留空不修改' : '无认证服务留空即可'" />
          </div>
          <template v-if="isEmb">
            <div class="field"><label>批量大小</label><input v-model.number="draft.batch_size" type="number" min="1" /></div>
            <div class="field"><label>超时（秒）</label><input v-model.number="draft.timeout" type="number" min="1" /></div>
          </template>
          <template v-else>
            <div class="field"><label>超时（秒）</label><input v-model.number="draft.timeout" type="number" min="1" /></div>
            <div class="field"><label class="toggle"><input v-model="draft.enabled" type="checkbox" /> 启用</label></div>
          </template>
          <div class="field full"><label class="toggle"><input v-model="draft.is_default" type="checkbox" /> 设为默认接口</label></div>
          <div v-if="isRerank" class="field full hint-line">支持 OpenAI 风格 /rerank 接口，兼容 Jina、Cohere、SiliconFlow、Xinference、vLLM、TEI 等服务的响应格式；未配置或调用失败时自动回退粗排，不影响检索与问答。</div>
          <div v-if="fetchMsg" class="field full" :class="fetchOk ? 'ok-text' : 'warn-text-inline'">{{ fetchMsg }}</div>
        </div>
        <div class="modal-actions">
          <button class="secondary" @click="closeModal">取消</button>
          <button class="primary" @click="saveProfile" :disabled="saving">{{ saving ? '保存中…' : '保存' }}</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { get, post, put, del, askConfirm, toast } from '../api'

const props = defineProps({
  kind: { type: String, required: true },
  teamId: { type: [Number, String], default: null },   // 传入则为团队共享接口
  readonly: { type: Boolean, default: false },          // 只读展示（非团队管理者）
})
const isEmb = computed(() => props.kind === 'embedding')
const isRerank = computed(() => props.kind === 'rerank')
const isTeam = computed(() => props.teamId !== null && props.teamId !== undefined && props.teamId !== '')
const kindLabel = computed(() => isEmb.value ? '向量化接口' : (isRerank.value ? '重排序接口' : '问答接口'))
const icon = computed(() => isEmb.value ? '🧠' : (isRerank.value ? '🎯' : '💬'))
const cardCls = computed(() => isEmb.value ? 'is-emb' : (isRerank.value ? 'is-rerank' : 'is-qa'))
const headTitle = computed(() => `${icon.value} ${isEmb.value ? '向量化接口' : (isRerank.value ? '重排序接口' : '问答服务接口')}`)
const modelPlaceholder = computed(() => isEmb.value ? '自动探测' : '—')
const headDesc = computed(() => {
  if (isTeam.value) {
    if (isEmb.value) return '团队共享接口：团队知识库只能绑定本团队的向量化接口，删除前需先改绑引用它的知识库。'
    if (isRerank.value) return '团队共享接口：团队知识库检索默认使用标记的团队重排序接口；未配置时自动回退粗排。'
    return '团队共享接口：团队知识库问答默认使用标记的团队问答接口。'
  }
  if (isEmb.value) return '知识库绑定其中一个接口；删除前需先改绑引用它的知识库。'
  if (isRerank.value) return '检索时可开启重排序：先粗排召回候选片段，再用重排序接口精排取 Top-K。未配置或调用失败时自动回退粗排，不影响检索与问答。'
  return '问答接口用于测试问答，默认使用标记的接口。'
})
const base = computed(() => isTeam.value ? `/api/teams/${props.teamId}/profiles/${props.kind}` : `/api/profiles/${props.kind}`)

const list = ref([])
const loading = ref(true)
const refreshing = ref(false)
const modal = ref(false)
const editing = ref(false)
const saving = ref(false)
const testingId = ref(null)
const testResult = ref(null)
const models = ref([])
const fetching = ref(false)
const fetchMsg = ref('')
const fetchOk = ref(false)
const pickerEl = ref(null)
const modelOpen = ref(false)
const modelActive = ref(0)
const matchedModels = computed(() => {
  const q = (draft.value.model || '').trim().toLowerCase()
  if (!q || models.value.some(m => m === draft.value.model)) return models.value
  return models.value.filter(m => m.toLowerCase().includes(q))
})
const noModelMatch = computed(() => matchedModels.value.length === 0 && models.value.length > 0)
// 手输内容没有匹配项时回退显示全部已获取模型，避免下拉突然消失、随时可改选
const filteredModels = computed(() => matchedModels.value.length ? matchedModels.value : models.value)

function onDocClick(e) {
  if (pickerEl.value && !pickerEl.value.contains(e.target)) modelOpen.value = false
}
onMounted(() => document.addEventListener('click', onDocClick))
onBeforeUnmount(() => document.removeEventListener('click', onDocClick))

function onModelFocus() { if (models.value.length) modelOpen.value = true }
function onModelInput() { modelActive.value = 0; modelOpen.value = models.value.length > 0 }
function toggleModelList() { modelOpen.value = !modelOpen.value; modelActive.value = 0 }
function moveModelSel(delta) {
  if (!modelOpen.value) { modelOpen.value = true; modelActive.value = 0; return }
  const n = filteredModels.value.length
  if (n) modelActive.value = (modelActive.value + delta + n) % n
}
function onModelEnter() {
  if (modelOpen.value && filteredModels.value[modelActive.value]) pickModel(filteredModels.value[modelActive.value])
}
function pickModel(m) {
  draft.value.model = m
  modelOpen.value = false
}

function emptyDraft() {
  if (isEmb.value) {
    return { name: '', base_url: '', api_key: '', model: '', dimensions: 0, batch_size: 32, timeout: 30, enabled: true, is_default: false, api_key_set: false }
  }
  return { name: '', base_url: '', api_key: '', model: '', timeout: isRerank.value ? 15 : 60, enabled: true, is_default: false, api_key_set: false }
}
const draft = ref(emptyDraft())

// 以 base（个人 / 某团队 × 类型）为键缓存已拉到的列表：来回切团队时先用缓存立刻展示，再后台静默刷新，
// 既不会闪白/整块重绘，也不会把上一个范围的接口错显示到当前范围。
const cache = new Map() // base -> list
let reqSeq = 0

async function load() {
  const target = base.value
  const seq = ++reqSeq
  const cached = cache.get(target)
  if (cached) {
    list.value = cached
    loading.value = false
    refreshing.value = true
  } else {
    list.value = []
    loading.value = true
    refreshing.value = false
  }
  try {
    const data = await get(target)
    if (seq !== reqSeq || base.value !== target) return   // 已切走，丢弃过期响应
    const arr = Array.isArray(data) ? data : []
    list.value = arr
    cache.set(target, arr)
  } catch {
    if (seq !== reqSeq || base.value !== target) return
    if (!cached) list.value = []
  } finally {
    if (seq === reqSeq) { loading.value = false; refreshing.value = false }
  }
}
// base 随团队 / 类型变化时重新拉取（团队无接口时不会残留上一次/个人的列表）
watch(base, () => {
  testResult.value = null
  load()
}, { immediate: true })

function openCreate() {
  if (props.readonly) return
  editing.value = false
  draft.value = emptyDraft()
  models.value = []
  modelOpen.value = false
  modelActive.value = 0
  fetchMsg.value = ''
  modal.value = true
}
function openEdit(p) {
  if (props.readonly) return
  editing.value = true
  draft.value = { ...emptyDraft(), ...p }
  models.value = []
  modelOpen.value = false
  modelActive.value = 0
  fetchMsg.value = ''
  modal.value = true
}
function closeModal() { modal.value = false; modelOpen.value = false }

async function fetchModels() {
  fetching.value = true
  fetchMsg.value = ''
  try {
    const r = await post(`${base.value}/models`, {
      base_url: draft.value.base_url || '', api_key: draft.value.api_key || '', model: draft.value.model || '',
    }, { silent: true })
    if (r.ok && r.models?.length) {
      models.value = r.models
      fetchOk.value = true
      modelActive.value = 0
      modelOpen.value = true
      fetchMsg.value = `✓ 已获取 ${r.models.length} 个模型，可在上方下拉中选择或直接手动填写`
    } else {
      models.value = []
      modelOpen.value = false
      fetchOk.value = false
      fetchMsg.value = '获取失败，请手动填写' + (r.error ? `（${r.error}）` : '')
    }
  } catch {
    models.value = []; modelOpen.value = false; fetchOk.value = false; fetchMsg.value = '获取失败，请手动填写'
  } finally { fetching.value = false }
}

async function saveProfile() {
  if (!draft.value.name?.trim() || !draft.value.base_url?.trim()) { toast('请填写名称与接口地址', 'error'); return }
  saving.value = true
  try {
    const payload = { ...draft.value }
    delete payload.api_key_set
    if (editing.value) await put(`${base.value}/${draft.value.id}`, payload)
    else await post(base.value, payload)
    toast('已保存', 'success')
    modal.value = false
    await load()
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally { saving.value = false }
}

async function setDefault(p) {
  try { await post(`${base.value}/${p.id}/default`); toast('已设为默认', 'success'); await load() }
  catch (e) { /* 失败原因已由 api 层统一提示（含标题） */ }
}

async function removeProfile(p) {
  const ok = await askConfirm(`确定删除接口「${p.name}」？`, '删除接口', '确认删除', true)
  if (!ok) return
  try { await del(`${base.value}/${p.id}`); toast('已删除', 'success'); await load() }
  catch (e) {
    // 后端 detail 已带具体知识库名称，api.js 会 toast；这里不重复提示
  }
}

async function testProfile(p) {
  testingId.value = p.id
  testResult.value = null
  try {
    const r = await post(`${base.value}/test`, { profile_id: p.id }, { silent: true })
    testResult.value = { id: p.id, ok: r.ok, message: r.message }
  } catch (e) {
    testResult.value = { id: p.id, ok: false, message: e.message || '请求失败' }
  } finally { testingId.value = null }
}
</script>

<style scoped>
.pm-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; margin-bottom: 20px; }
.pm-head h3 { font-size: 17px; margin-bottom: 4px; }
.pm-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 18px; transition: opacity .16s ease; }
.pm-grid.refreshing { opacity: .78; }
.pm-card {
  position: relative; display: flex; flex-direction: column; overflow: hidden; color: #fff;
  border: 1px solid transparent; border-radius: 18px;
  box-shadow: var(--shadow); transition: transform .2s, box-shadow .2s;
  text-shadow: 0 1px 2px rgba(70,35,140,.28);
}
.pm-card:hover { transform: translateY(-4px); box-shadow: 0 10px 24px rgba(49,46,129,.3), 0 20px 48px rgba(49,46,129,.22); }
/* 向量化接口：淡紫渐变 */
.pm-card.is-emb { background: linear-gradient(140deg, #7c6ef0, #9b7bf5 55%, #b39bf8); }
/* 问答服务：偏蓝的淡紫，同为紫色系 */
.pm-card.is-qa { background: linear-gradient(140deg, #6d86f0, #8b93f5 55%, #a5a8f8); }
/* 重排序接口：青绿渐变，与向量化/问答一眼区分 */
.pm-card.is-rerank { background: linear-gradient(140deg, #1fa88f, #2bb9a0 55%, #57d2bb); }
/* 默认接口：金色描边 + 暖色光晕，和普通项一眼区分 */
.pm-card.default { border: 2px solid #f3b33d; box-shadow: 0 0 0 1px rgba(243,179,61,.4), 0 6px 20px rgba(243,179,61,.3), 0 16px 40px rgba(76,29,149,.2); }
.pm-headrow { display: flex; align-items: flex-start; gap: 12px; padding: 20px 20px 14px; }
.pm-icon {
  width: 46px; height: 46px; flex-shrink: 0; border-radius: 13px; display: flex; align-items: center; justify-content: center;
  font-size: 22px; background: rgba(255,255,255,.18); box-shadow: inset 0 0 0 1px rgba(255,255,255,.25);
}
.pm-ident { min-width: 0; flex: 1; padding-top: 2px; }
.pm-name { display: block; font-size: 16px; font-weight: 700; color: #fff; line-height: 1.35; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pm-sub { display: block; font-size: 12px; color: rgba(255,255,255,.7); margin-top: 2px; }
.pm-badges { display: flex; gap: 6px; margin-top: 6px; flex-wrap: wrap; }
.badge { font-size: 11px; font-weight: 600; padding: 2px 9px; border-radius: 20px; display: inline-flex; align-items: center; gap: 4px; }
.badge.default { background: linear-gradient(135deg, #f7c458, #ef9f1c); color: #fff; box-shadow: 0 2px 6px rgba(239,159,28,.4); text-shadow: none; }
.badge.off { background: rgba(255,255,255,.18); color: rgba(255,255,255,.85); }
.pm-tools { display: flex; gap: 6px; flex-shrink: 0; }
.icon-btn { width: 32px; height: 32px; padding: 0; border-radius: 9px; border-color: transparent; font-size: 13px; background: rgba(255,255,255,.14); color: #fff; }
.icon-btn.danger { color: #fff; }
.icon-btn:hover, .icon-btn.danger:hover { background: rgba(255,255,255,.28); color: #fff; border-color: transparent; }
.pm-url { margin: 0 20px 14px; display: flex; align-items: center; gap: 8px; background: rgba(255,255,255,.12); border-color: transparent; border-radius: 9px; padding: 8px 11px; font-size: 12px; color: rgba(255,255,255,.92); }
.pm-url .globe { flex-shrink: 0; opacity: .7; }
.pm-url .txt { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pm-stats { display: grid; grid-template-columns: 1.5fr 1fr 1fr; margin: 0 20px 16px; background: rgba(255,255,255,.12); border-color: transparent; border-radius: 11px; overflow: hidden; }
.pm-stat { padding: 9px 10px; min-width: 0; }
.pm-stat + .pm-stat { border-left: 1px solid rgba(255,255,255,.15); }
.pm-stat .k { display: block; font-size: 10px; color: rgba(255,255,255,.62); letter-spacing: .3px; margin-bottom: 2px; }
.pm-stat .v { display: block; font-size: 12.5px; font-weight: 600; color: #fff; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pm-stat .v.ok { color: #6ee7b7; }
.pm-stat .v.warn { color: rgba(255,255,255,.62); font-weight: 500; }
.pm-foot { margin-top: auto; display: flex; align-items: center; gap: 8px; padding: 12px 20px; border-top: 1px solid rgba(255,255,255,.15); }
.pm-foot .spacer { flex: 1; }
.act-btn { font-size: 12.5px; padding: 6px 12px; color: #fff; }
.act-btn:hover:not(:disabled) { background: rgba(255,255,255,.15); color: #fff; }
.test-line { margin: 0 20px 16px; padding: 9px 12px; border-radius: 9px; font-size: 12px; display: flex; gap: 8px; align-items: flex-start; }
.test-line.ok { background: rgba(16,185,129,.3); color: #a7f3d0; }
.test-line.bad { background: rgba(239,68,68,.3); color: #fecaca; }
.modal-mask { position: fixed; inset: 0; background: rgba(20,26,45,.42); display: flex; align-items: center; justify-content: center; z-index: 3000; padding: 16px; }
.modal { width: min(620px, 100%); max-height: 88vh; overflow-y: auto; background: #fff; border-radius: 14px; box-shadow: 0 18px 60px rgba(0,0,0,.2); }
.modal-head { display: flex; justify-content: space-between; align-items: center; padding: 16px 20px; border-bottom: 1px solid var(--line); }
.modal-head h3 { font-size: 16px; }
.modal-body { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; padding: 18px 20px; }
.modal-body .full { grid-column: 1 / -1; }
.modal-body label { display: block; margin-bottom: 6px; font-size: 13px; }
.modal-body input { width: 100%; }
.input-with-btn { display: flex; gap: 8px; }
.input-with-btn input { flex: 1; min-width: 0; }

/* 获取模型后的自定义浅色下拉：替代浏览器原生 datalist 黑底弹层 */
.model-picker { position: relative; }
.model-picker > input { padding-right: 38px; }
.model-picker.open > input { border-color: var(--primary); box-shadow: 0 0 0 3px rgba(79,70,229,.12); }
.model-caret {
  position: absolute; right: 4px; top: 50%; transform: translateY(-50%);
  width: 32px; height: 32px; padding: 0; border: 0; background: transparent;
  color: var(--muted); border-radius: 8px; font-size: 12px;
}
.model-caret:hover:not(:disabled) { background: var(--primary-soft); color: var(--primary); border: 0; transform: translateY(-50%); }
.model-caret .caret { display: inline-block; transition: transform .18s ease; }
.model-picker.open .caret { transform: rotate(180deg); }
.model-dropdown {
  position: absolute; left: 0; right: 0; top: calc(100% + 6px); z-index: 3100;
  background: #fff; border: 1px solid var(--line); border-radius: 12px;
  box-shadow: 0 12px 32px rgba(20,30,60,.16), 0 2px 8px rgba(20,30,60,.06);
  overflow: hidden; animation: pm-drop .14s ease;
}
@keyframes pm-drop { from { opacity: 0; transform: translateY(-4px); } to { opacity: 1; transform: translateY(0); } }
.model-drop-head {
  display: flex; justify-content: space-between; align-items: center; gap: 8px;
  padding: 7px 12px; font-size: 11.5px; color: var(--muted); white-space: nowrap;
  background: var(--line-soft); border-bottom: 1px solid var(--line);
}
.model-drop-head > span:first-child { overflow: hidden; text-overflow: ellipsis; }
.model-drop-tip { color: var(--primary); font-size: 11px; flex-shrink: 0; }
.model-drop-list { max-height: 210px; overflow-y: auto; padding: 5px; }
.model-option {
  width: 100%; display: flex; align-items: center; gap: 9px; text-align: left;
  padding: 8px 10px; border: 0; border-radius: 8px; background: transparent;
  font-size: 13px; color: var(--text);
}
.model-option:hover:not(:disabled), .model-option.active {
  background: var(--primary-soft); color: var(--primary); border: 0; transform: none;
}
.model-option.chosen { color: var(--primary); font-weight: 600; }
.model-dot { width: 6px; height: 6px; flex-shrink: 0; border-radius: 50%; background: var(--muted); }
.model-option.chosen .model-dot, .model-option.active .model-dot { background: var(--primary); }
.model-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; }
.model-check { color: var(--primary); font-size: 13px; font-weight: 700; }
.modal-actions { display: flex; justify-content: flex-end; gap: 10px; padding: 14px 20px; border-top: 1px solid var(--line); }
.ok-text { color: var(--ok); font-size: 12px; }
.warn-text-inline { color: var(--warn); font-size: 12px; }
.toggle { display: flex; align-items: center; gap: 8px; cursor: pointer; }
.toggle input { width: 16px; }
.hint-line { font-size: 12px; color: var(--muted); line-height: 1.55; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
.tag { font-size: 11px; padding: 2px 8px; border-radius: 10px; }
.tag.green { background: #e9f9f0; color: var(--ok); }
.tag.red { background: var(--danger-soft); color: var(--danger); }
.empty-line { color: var(--muted); font-size: 13px; padding: 20px 0; }
@media (max-width: 640px) { .modal-body { grid-template-columns: 1fr; } }
</style>
