<template>
  <div class="token-page">
    <div class="page-head">
      <h1 class="head-title"><KeyRound :size="23" /> API Token</h1>
      <p class="t2">管理用于 MCP 客户端访问的凭证，每个用户独立隔离。在右侧为选中的 Token 配置可访问的文档。</p>
    </div>

    <div class="token-columns">
      <!-- 左栏：创建 / 列表 / MCP 示例 -->
      <div class="col-left">
        <div class="toolbar">
          <button class="primary create-btn" @click="openCreate">＋ 创建 Token</button>
          <input v-model="search" class="search" placeholder="🔎 按名称搜索 Token…" />
          <button class="ghost mcp-btn" @click="mcpModal = true">🔌 MCP 接入示例</button>
        </div>

        <div class="card list-card">
          <div class="section-title">
            <h3>📋 已有 Token <span class="muted" style="font-size:13px">({{ filteredTokens.length }}/{{ tokens.length }})</span></h3>
          </div>
          <div class="list-scroll">
            <table v-if="filteredTokens.length">
              <thead><tr><th>名称</th><th>授权范围</th><th>状态</th><th style="text-align:right">操作</th></tr></thead>
              <tbody>
                <tr
                  v-for="t in pagedTokens" :key="t.id"
                  :class="{ 'row-active': active && active.id === t.id }"
                  @click="selectToken(t)"
                >
                  <td>
                    <b>{{ t.name }}</b>
                    <span v-if="t.query_rewrite && t.query_rewrite !== 'off'" class="rw-tag" :title="'服务端问题改写：' + (t.query_rewrite === 'always' ? '总是改写' : '低分兜底')">
                      🧠 {{ t.query_rewrite === 'always' ? '总是改写' : '低分兜底' }}
                    </span>
                    <span v-if="t.mcp_images === false" class="no-img-tag" title="MCP 检索命中图片块时不附原图，只返回 OCR 文字">
                      🚫 不附原图
                    </span>
                  </td>
                  <td>
                    <span class="scope-tag">{{ t.team_count ? `${t.team_count} 团队 · ` : '' }}{{ t.kb_count }} 库 / {{ t.doc_count }} 文档</span>
                    <span v-if="t.stale_count" class="stale-tag" :title="`${t.stale_count} 篇已授权文档因人员权限变更已失效`">⚠ {{ t.stale_count }} 失效</span>
                  </td>
                  <td>
                    <label class="switch" @click.stop :title="t.revoked ? '点击启用' : '点击吊销'">
                      <input type="checkbox" :checked="!t.revoked" @change="toggle(t)" />
                      <span class="track"></span>
                      <span class="sw-label">{{ t.revoked ? '已停用' : '启用中' }}</span>
                    </label>
                  </td>
                  <td style="text-align:right" class="ops" @click.stop>
                    <button class="danger" @click="removeToken(t)" title="删除 Token">删除</button>
                  </td>
                </tr>
              </tbody>
            </table>
            <div v-else class="empty" style="padding:24px">{{ tokens.length ? '没有匹配的 Token' : '暂无 Token' }}</div>
          </div>
          <div class="pager">
            <span class="muted">共 {{ filteredTokens.length }} 条 · 第 {{ page }}/{{ totalPages }} 页</span>
            <div class="pager-btns">
              <button class="ghost" :disabled="page <= 1" @click="page--">‹ 上一页</button>
              <button class="ghost" :disabled="page >= totalPages" @click="page++">下一页 ›</button>
            </div>
          </div>
        </div>

      </div>

      <!-- 右栏：Token 权限文档预览 / 编辑 -->
      <div class="col-right">
        <div class="card perm-card">
          <div class="section-title">
            <h3>🔑 权限文档 · {{ active ? active.name : '未选择' }}</h3>
            <div v-if="active" class="row" style="gap:8px">
              <button class="ghost" @click="selectAll">全选</button>
              <button class="ghost" @click="clearSel">清空</button>
            </div>
          </div>

          <div v-if="!active" class="empty-center">
            <div style="font-size:40px">🔐</div>
            <p>请在左侧选择一个 Token，查看并配置其可访问的文档。</p>
          </div>

          <template v-else>
            <div class="opt-row">
              <div class="rw-box opt-card">
                <div class="rw-head">
                  <b>🧠 问题改写</b>
                  <span class="hint opt-hint" :title="rwHint">{{ rwHint }}</span>
                </div>
                <select
                  class="rw-select"
                  :value="active.query_rewrite || 'off'"
                  :disabled="rwSaving"
                  @change="changeRewrite($event.target.value)"
                >
                  <option value="off">关闭（默认，不改写）</option>
                  <option value="fallback">低分兜底：无命中或最高分偏低时才改写重检</option>
                  <option value="always">总是改写：每次检索都生成 1~3 条改写查询</option>
                </select>
              </div>
              <div class="img-box opt-card">
                <div class="rw-head">
                  <b>🖼 MCP 返回原图</b>
                  <span class="hint opt-hint" :title="imgHint">{{ imgHint }}</span>
                </div>
                <label class="switch img-toggle">
                  <input
                    type="checkbox"
                    :checked="active.mcp_images !== false"
                    :disabled="imgSaving"
                    @change="changeMcpImages($event.target.checked)"
                  />
                  <span class="track"></span>
                  <span class="sw-label">{{ active.mcp_images === false ? '已关闭：只返回 OCR 文字，不附原图' : '已开启：命中图片块时附带原图' }}</span>
                </label>
              </div>
            </div>
            <p class="hint">按「团队 → 知识库 → 文档」勾选，最终范围自动与您的有效权限取交集；未勾选任何文档 = 无权访问。</p>
            <div v-if="staleDocs.length" class="stale-banner">
              <span>⚠ {{ staleDocs.length }} 篇已授权文档因人员权限变更失效，不再实际可访问；保存权限即可自动清理。</span>
              <button class="inline-btn" @click="savePerm(true)" :disabled="saving">立即清理</button>
            </div>
            <div class="field search-field">
              <div class="search-box">
                <input v-model="docQuery" placeholder="🔎 过滤团队 / 知识库 / 文档名（可选）" />
                <button v-if="docQuery" class="search-clear" @click="docQuery = ''">×</button>
              </div>
            </div>

            <div v-if="tree.length" class="kb-tree">
              <div v-for="g in visibleTree" :key="g.scope_key" class="team-group">
                <div class="team-row" @click="g.expanded = !g.expanded">
                  <span
                    class="tri-check"
                    :class="teamState(g)"
                    @click.stop="toggleTeam(g)"
                    :title="teamState(g) === 'checked' ? '取消全选该空间' : '全选该空间文档'"
                  >{{ teamState(g) === 'checked' ? '✓' : teamState(g) === 'partial' ? '−' : '' }}</span>
                  <span class="team-toggle">{{ g.expanded ? '▾' : '▸' }}</span>
                  <span class="team-icon">{{ g.team_id ? '🏢' : '👤' }}</span>
                  <span class="team-name">{{ g.team_name }}</span>
                  <span class="muted group-count">{{ g.kbs.length }} 库 / {{ groupDocIds(g).length }} 文档</span>
                </div>
                <div v-if="g.expanded" class="group-kbs">
                  <div v-for="kb in g.kbs" :key="kb.kb_id" class="tree-node">
                    <div class="kb-row">
                      <span
                        class="tri-check"
                        :class="kbState(kb)"
                        @click="toggleKb(kb)"
                        :title="kbState(kb) === 'checked' ? '取消全选' : '全选该库文档'"
                      >{{ kbState(kb) === 'checked' ? '✓' : kbState(kb) === 'partial' ? '−' : '' }}</span>
                      <span class="kb-toggle" @click="kb.expanded = !kb.expanded">{{ kb.expanded ? '▾' : '▸' }}</span>
                      <span class="kb-name" @click="kb.expanded = !kb.expanded">{{ kb.kb_name }}</span>
                      <span v-if="kb.access_level" class="access-tag" :title="'交集后有效权限：' + levelLabel(kb.access_level)">
                        {{ levelLabel(kb.access_level) }}{{ kb.can_download ? ' · 可下载' : '' }}
                      </span>
                      <span class="muted kb-count">{{ kb.docs.length }} 文档</span>
                    </div>
                    <div v-if="kb.expanded" class="doc-list">
                      <label v-for="d in kb.docs" :key="d.doc_id" class="doc-check">
                        <input type="checkbox" :value="d.doc_id" v-model="selectedDocIds" />
                        <span>{{ d.filename }}</span>
                      </label>
                      <div v-if="!kb.docs.length" class="hint">该库暂无可用文档</div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
            <div v-else class="hint">暂无知识库/文档，请先在「知识库」中导入文档。</div>

            <div class="perm-foot">
              <span class="hint" style="margin:0">已选 {{ selectedDocIds.length }} 篇有效文档</span>
              <button class="primary" @click="savePerm()" :disabled="saving || (!permDirty && !staleDocs.length)">{{ saving ? '保存中…' : '保存权限' }}</button>
            </div>
          </template>
        </div>
      </div>
    </div>

    <!-- 创建 Token 弹窗 -->
    <div v-if="createModal" class="modal-mask" @click.self="closeCreate">
      <div class="modal create-modal">
        <div class="modal-head">
          <h3>创建新 Token</h3>
          <button class="ghost" @click="closeCreate">✕</button>
        </div>
        <template v-if="!createdToken">
          <div class="field">
            <label>名称</label>
            <input v-model="name" placeholder="给 Token 起个名字，如 my-agent" @keyup.enter="create" />
          </div>
          <div v-if="nameDup" class="pwd-mismatch">同一账号下已存在名为「{{ name.trim() }}」的 Token，请换一个名称</div>
          <p class="hint">名称在同一账号下不可重复；创建后需为该 Token 配置可访问的文档，未授权任何文档时无权访问内容。</p>
          <div class="modal-actions">
            <button class="secondary" @click="closeCreate">取消</button>
            <button class="primary" @click="create" :disabled="!name.trim() || nameDup || creating">{{ creating ? '创建中…' : '创建' }}</button>
          </div>
        </template>
        <template v-else>
          <div class="token-reveal">
            <div class="row"><b>✅ 创建成功，请立即复制保存（仅显示一次）</b></div>
            <pre class="code-block">{{ createdToken.token }}</pre>
            <button class="copy-btn" @click="copy(createdToken.token)">📋 一键复制</button>
          </div>
          <div class="modal-actions">
            <button class="secondary" @click="closeCreate">关闭</button>
            <button class="primary" @click="goAuth">前往授权 →</button>
          </div>
        </template>
      </div>
    </div>

    <!-- MCP 接入示例弹窗 -->
    <div v-if="mcpModal" class="modal-mask" @click.self="mcpModal = false">
      <div class="modal">
        <div class="modal-head">
          <h3>🔌 MCP 接入配置示例</h3>
          <button class="ghost" @click="mcpModal = false">✕</button>
        </div>
        <pre class="code-block">{{ mcpExample }}</pre>
        <div class="modal-actions">
          <button class="secondary" @click="mcpModal = false">关闭</button>
          <button class="primary" @click="copy(mcpExample)">复制</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onActivated, watch } from 'vue'
import { KeyRound } from 'lucide-vue-next'
import { get, post, put, del, toast, askConfirm } from '../api'

const tokens = ref([])
const name = ref('')
const nameDup = computed(() => {
  const v = name.value.trim().toLowerCase()
  return !!v && tokens.value.some(t => t.name.trim().toLowerCase() === v)
})
const search = ref('')
const page = ref(1)
const pageSize = 10
const createModal = ref(false)
const mcpModal = ref(false)
const createdToken = ref(null)   // 新建成功后暂存的 token（含明文），供复制/前往授权使用
const creating = ref(false)
const rwHint = '该 Token 调 retrieve / ask 时，服务端先用问答模型把问题改写成 1~3 条检索查询补充召回（原始问题始终参与）。'
const imgHint = '开启后该 Token 调 retrieve 命中图片块（docx 内嵌截图等）时，原图会作为 image content 一并返回（最多 4 张、长边缩到 1600 并转 JPEG）；不支持看图的客户端建议关闭，避免白占上下文。'
const active = ref(null)
const rwSaving = ref(false)
const imgSaving = ref(false)

// 三层权限树：[{team_id, team_name, scope_key, expanded, kbs:[{kb_id, kb_name, access_level, allow_download, expanded, docs:[...]}]}]
const tree = ref([])
const selectedDocIds = ref([])
const staleDocs = ref([])        // 已授权但因人员权限变更失效的文档
const initialIds = ref('')       // 进入时快照，用于判断是否修改
const docQuery = ref('')
const saving = ref(false)
const LEVEL_LABELS = { none: '无权', snippet: '仅片段', read: '只读', edit: '可编辑', manage: '可管理' }
function levelLabel(v) { return LEVEL_LABELS[v] || v }

const filteredTokens = computed(() => {
  const q = search.value.trim().toLowerCase()
  if (!q) return tokens.value
  return tokens.value.filter(t => t.name.toLowerCase().includes(q))
})
const totalPages = computed(() => Math.max(1, Math.ceil(filteredTokens.value.length / pageSize)))
const pagedTokens = computed(() => filteredTokens.value.slice((page.value - 1) * pageSize, page.value * pageSize))
watch(search, () => { page.value = 1 })
watch(filteredTokens, () => { if (page.value > totalPages.value) page.value = totalPages.value })
const visibleTree = computed(() => {
  const kw = docQuery.value.trim().toLowerCase()
  if (!kw) return tree.value
  return tree.value.map(g => {
    const teamHit = (g.team_name || '').toLowerCase().includes(kw)
    const kbs = g.kbs.map(kb => {
      const kbHit = (kb.kb_name || '').toLowerCase().includes(kw)
      const docs = (teamHit || kbHit)
        ? kb.docs
        : kb.docs.filter(d => d.filename.toLowerCase().includes(kw))
      return { ...kb, docs, expanded: true }
    }).filter(kb => kb.docs.length)
    return { ...g, kbs, expanded: true }
  }).filter(g => g.kbs.length)
})
const permDirty = computed(() => {
  if (!active.value) return false
  const cur = JSON.stringify([...selectedDocIds.value].map(Number).sort((a, b) => a - b))
  return cur !== initialIds.value
})

const mcpExample = `{
  "mcpServers": {
    "kb-mini": {
      "type": "streamable-http",
      "url": "http://你的内网地址:8010/mcp",
      "headers": { "Authorization": "Bearer 你的Token" }
    }
  }
}`

onActivated(async () => {
  await load()
  await loadTree()
})
async function load() { tokens.value = await get('/api/auth/tokens') }

async function loadTree() {
  const raw = await get('/api/auth/tokens/doc-tree')
  tree.value = (raw || []).map(g => ({
    team_id: g.team_id,
    team_name: g.team_name,
    scope_key: g.scope_key,
    expanded: true,
    kbs: (g.kbs || []).map(kb => ({
      kb_id: kb.kb_id,
      kb_name: kb.kb_name,
      access_level: kb.access_level,
      allow_download: kb.allow_download,
      can_download: kb.can_download,
      expanded: true,
      docs: (kb.docs || []).map(d => ({ doc_id: d.doc_id, filename: d.filename })),
    })),
  }))
}

function openCreate() {
  name.value = ''
  createdToken.value = null
  createModal.value = true
}
function closeCreate() {
  createModal.value = false
  name.value = ''
  createdToken.value = null
}

async function create() {
  if (!name.value.trim() || creating.value) return
  creating.value = true
  try {
    // 创建时不带权限，一律创建后在弹窗复制、再前往右侧配置
    const t = await post('/api/auth/tokens', { name: name.value.trim() })
    createdToken.value = t
    name.value = ''
    toast('Token 已创建，请复制保存并前往授权', 'success')
    await load()
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally {
    creating.value = false
  }
}

async function goAuth() {
  const created = createdToken.value
  closeCreate()
  if (!created) return
  // 用列表里的完整对象进入右侧授权编辑界面
  const fresh = tokens.value.find(x => x.id === created.id)
  if (fresh) await selectToken(fresh)
}

async function selectToken(t) {
  if (t.revoked) { toast('已吊销的 Token 无法配置权限', 'error'); return }
  active.value = t
  docQuery.value = ''
  staleDocs.value = []
  await loadTree()
  try {
    const p = await get(`/api/auth/tokens/${t.id}/permissions`)
    const ids = (p.doc_ids || []).map(Number).sort((a, b) => a - b)
    selectedDocIds.value = ids
    staleDocs.value = p.stale_docs || []
    initialIds.value = JSON.stringify(ids)
  } catch (e) {
    selectedDocIds.value = []
    initialIds.value = '[]'
    /* 失败原因已由 api 层统一提示（含标题） */
  }
}

function groupDocIds(g) {
  const ids = []
  for (const kb of g.kbs) for (const d of kb.docs) ids.push(d.doc_id)
  return ids
}
function triState(ids) {
  if (!ids.length) return ''
  const sel = new Set(selectedDocIds.value.map(Number))
  const n = ids.filter(id => sel.has(id)).length
  if (!n) return ''
  return n === ids.length ? 'checked' : 'partial'
}
function applyToggle(ids, checked) {
  const cur = new Set(selectedDocIds.value.map(Number))
  for (const id of ids) {
    if (checked) cur.delete(id)
    else cur.add(id)
  }
  selectedDocIds.value = [...cur]
}
function kbState(kb) { return triState(kb.docs.map(d => d.doc_id)) }
function teamState(g) { return triState(groupDocIds(g)) }
function toggleKb(kb) { applyToggle(kb.docs.map(d => d.doc_id), kbState(kb) === 'checked') }
function toggleTeam(g) { applyToggle(groupDocIds(g), teamState(g) === 'checked') }
function selectAll() {
  const all = []
  for (const g of tree.value) for (const kb of g.kbs) for (const d of kb.docs) all.push(d.doc_id)
  selectedDocIds.value = all
}
function clearSel() { selectedDocIds.value = [] }

async function savePerm(force = false) {
  if (!active.value) return
  if (!force && !permDirty.value && !staleDocs.value.length) return
  saving.value = true
  try {
    const doc_ids = [...selectedDocIds.value].map(Number)
    const p = await put(`/api/auth/tokens/${active.value.id}/permissions`, { doc_ids })
    initialIds.value = JSON.stringify([...doc_ids].sort((a, b) => a - b))
    staleDocs.value = p?.stale_docs || []
    toast(p?.stale_doc_ids?.length ? '权限已保存，并清理了失效授权' : '权限已保存', 'success')
    await load()
    await loadTree()
    const fresh = tokens.value.find(x => x.id === active.value.id)
    if (fresh) active.value = fresh
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally {
    saving.value = false
  }
}

async function changeRewrite(mode) {
  if (!active.value || rwSaving.value) return
  rwSaving.value = true
  try {
    const r = await put(`/api/auth/tokens/${active.value.id}/rewrite`, { mode })
    toast(r?.message || '问题改写设置已保存', 'success')
    await load()
    const fresh = tokens.value.find(x => x.id === active.value.id)
    if (fresh) active.value = fresh
  } catch (e) {
    await load()
  } finally {
    rwSaving.value = false
  }
}

async function changeMcpImages(enabled) {
  if (!active.value || imgSaving.value) return
  imgSaving.value = true
  try {
    const r = await put(`/api/auth/tokens/${active.value.id}/mcp-images`, { enabled: !!enabled })
    toast(r?.message || '设置已保存', 'success')
    await load()
    const fresh = tokens.value.find(x => x.id === active.value.id)
    if (fresh) active.value = fresh
  } catch (e) {
    await load()
  } finally {
    imgSaving.value = false
  }
}

async function toggle(t) {
  try {
    const r = await post(`/api/auth/tokens/${t.id}/toggle`)
    toast(r?.message || '已切换', 'success')
    await load()
    // 同步右侧当前选中项的状态
    if (active.value && active.value.id === t.id) {
      const fresh = tokens.value.find(x => x.id === t.id)
      if (fresh) active.value = fresh
    }
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
    await load()
  }
}

async function removeToken(t) {
  if (!await askConfirm(`确认删除 Token「${t.name}」？此操作不可恢复，使用该 Token 的 MCP 客户端将立即失效。`, '删除 Token')) return
  try {
    await del(`/api/auth/tokens/${t.id}`)
    if (active.value && active.value.id === t.id) {
      active.value = null; selectedDocIds.value = []; initialIds.value = ''; staleDocs.value = []
    }
    await load()
    toast('已删除', 'success')
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  }
}

async function copy(text) {
  // 优先用 Clipboard API（仅安全上下文可用，如 localhost / HTTPS）
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text)
      toast('已复制到剪贴板', 'success')
      return
    } catch { /* 失败则走下方的降级方案 */ }
  }
  // 降级：textarea + execCommand，兼容局域网 IP / HTTP 等非安全上下文
  try {
    const ta = document.createElement('textarea')
    ta.value = text
    ta.setAttribute('readonly', '')
    ta.style.position = 'fixed'
    ta.style.top = '-1000px'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.select()
    ta.setSelectionRange(0, ta.value.length)
    const ok = document.execCommand('copy')
    document.body.removeChild(ta)
    if (ok) toast('已复制到剪贴板', 'success')
    else toast('复制失败，请手动选择复制', 'error')
  } catch {
    toast('复制失败，请手动选择复制', 'error')
  }
}
</script>

<style scoped>
.token-page { height: 100%; min-height: 0; display: flex; flex-direction: column; }
.page-head { margin-bottom: 18px; flex-shrink: 0; }
.page-head h1 { font-size: 24px; }
.token-columns { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 20px; flex: 1; min-height: 0; }
.col-left, .col-right { min-width: 0; min-height: 0; display: flex; flex-direction: column; gap: 18px; }
.col-left { overflow: hidden; }
.list-card { display: flex; flex-direction: column; flex: 1; min-height: 200px; }
.list-scroll { overflow-y: auto; flex: 1; min-height: 0; }
.pager { display: flex; justify-content: space-between; align-items: center; padding-top: 12px; margin-top: 4px; border-top: 1px solid var(--line-soft); flex-shrink: 0; font-size: 13px; }
.pager-btns { display: flex; gap: 6px; }

.section-title { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; gap: 12px; flex-shrink: 0; }
.section-title h3 { font-size: 16px; }
.toolbar { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 28px; flex-shrink: 0; }
.toolbar .create-btn { justify-self: start; padding: 9px 16px; white-space: nowrap; }
.toolbar .search { width: 240px; max-width: none; }
.toolbar .mcp-btn { justify-self: end; white-space: nowrap; }
.modal-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
.modal-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 18px; }
.pwd-mismatch { color: var(--danger); font-size: 12px; margin-top: 10px; }
.token-reveal { padding: 14px; background: #fffbe9; border: 1px solid #ffe08a; border-radius: 10px; }
.token-reveal pre { margin-top: 10px; word-break: break-all; white-space: pre-wrap; }
.token-reveal .copy-btn { margin-top: 10px; }
code { background: var(--line-soft); padding: 2px 6px; border-radius: 5px; font-size: 12px; }
.search { max-width: 200px; }
.scope-tag { background: var(--primary-soft, #eef2ff); color: var(--primary, #4f46e5); padding: 2px 8px; border-radius: 6px; font-size: 12px; }
.rw-tag { display: inline-block; margin-left: 6px; background: #f3e8ff; color: #7e22ce; padding: 2px 6px; border-radius: 6px; font-size: 11px; vertical-align: middle; }
.stale-tag { display: inline-block; margin-left: 6px; background: #fef3c7; color: #b45309; padding: 2px 6px; border-radius: 6px; font-size: 11px; }
.rw-box { display: flex; flex-direction: column; gap: 7px; background: #f7f5ff; border: 1px solid #e3dbff; border-radius: 10px; padding: 10px 12px; margin-bottom: 10px; flex-shrink: 0; }
.rw-head { display: flex; flex-direction: column; gap: 3px; }
.rw-head b { font-size: 13px; color: var(--text); }
.rw-head .hint { margin: 0; font-size: 12px; line-height: 1.5; }
.rw-select { width: 100%; max-width: 100%; }
.no-img-tag { display: inline-block; margin-left: 6px; background: #f1f5f9; color: #64748b; padding: 2px 6px; border-radius: 6px; font-size: 11px; vertical-align: middle; }
.img-box { display: flex; flex-direction: column; gap: 7px; background: #f2f9ff; border: 1px solid #cfe6fb; border-radius: 10px; padding: 10px 12px; margin-bottom: 10px; flex-shrink: 0; }
.img-toggle .sw-label { font-size: 12px; }
.opt-row { display: flex; gap: 10px; margin-bottom: 10px; align-items: stretch; }
.opt-row .opt-card { flex: 1 1 0; min-width: 0; margin-bottom: 0; }
.opt-hint { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; line-clamp: 2; word-break: break-word; cursor: help; }
.stale-banner { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-shrink: 0; font-size: 12px; color: #92400e; background: #fffbeb; border: 1px solid #fde68a; border-radius: 8px; padding: 8px 10px; margin-bottom: 10px; line-height: 1.5; }
.inline-btn { border: 0; background: transparent; color: var(--primary, #4f46e5); font-weight: 600; cursor: pointer; white-space: nowrap; padding: 0; }
.ops button { margin-left: 6px; }
.switch { display: inline-flex; align-items: center; gap: 7px; cursor: pointer; font-size: 12px; user-select: none; }
.switch input { position: absolute; opacity: 0; width: 0; height: 0; }
.switch .track { position: relative; width: 34px; height: 18px; background: #c7ccda; border-radius: 9px; transition: background .2s; flex-shrink: 0; }
.switch .track::after { content: ''; position: absolute; top: 2px; left: 2px; width: 14px; height: 14px; background: #fff; border-radius: 50%; transition: transform .2s; box-shadow: 0 1px 3px rgba(0,0,0,.2); }
.switch input:checked + .track { background: var(--primary, #4f46e5); }
.switch input:checked + .track::after { transform: translateX(16px); }
.switch .sw-label { color: var(--muted); }
tbody tr { cursor: pointer; }
tbody tr.row-active { background: var(--primary-soft, #eef2ff); }

/* 右侧权限卡：内部滚动，整体不超出界面 */
.perm-card { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.perm-card > .hint { flex-shrink: 0; margin: 0 0 10px; }
.empty-center { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; color: var(--muted); }
.search-field { margin-bottom: 10px; flex-shrink: 0; }
.search-box { display: flex; align-items: center; gap: 8px; border: 1px solid var(--line); border-radius: 8px; padding: 0 10px; }
.search-box input { flex: 1; border: 0; outline: 0; padding: 9px 0; }
.search-clear { border: 0; background: transparent; color: var(--muted); font-size: 18px; cursor: pointer; }
.kb-tree { flex: 1; min-height: 0; overflow: auto; }
.team-group { border: 1px solid var(--line); border-radius: 10px; margin-bottom: 12px; overflow: hidden; }
.team-row { display: flex; align-items: center; gap: 8px; padding: 10px 12px; background: #f2f5ff; border-bottom: 1px solid var(--line-soft); cursor: pointer; }
.team-toggle { cursor: pointer; color: var(--muted); width: 14px; text-align: center; }
.team-icon { font-size: 14px; }
.team-name { font-weight: 700; font-size: 14px; flex: 1; }
.group-count { font-size: 12px; }
.group-kbs { padding: 8px; }
.tree-node { border: 1px solid var(--line-soft); border-radius: 9px; margin-bottom: 8px; overflow: hidden; }
.tree-node:last-child { margin-bottom: 0; }
.kb-row { display: flex; align-items: center; gap: 8px; padding: 9px 10px; background: #fafbff; }
.tri-check { width: 16px; height: 16px; flex-shrink: 0; border: 1.5px solid #b9c0d0; border-radius: 4px; background: #fff; color: #fff; font-size: 12px; line-height: 13px; text-align: center; cursor: pointer; user-select: none; }
.tri-check.checked { background: var(--primary); border-color: var(--primary); }
.tri-check.partial { background: var(--primary-2, #a5b4fc); border-color: var(--primary-2, #a5b4fc); }
.kb-toggle { cursor: pointer; color: var(--muted); width: 14px; text-align: center; }
.kb-name { font-weight: 600; font-size: 13px; cursor: pointer; flex: 1; }
.access-tag { font-size: 11px; color: #475569; background: #eef2f6; border-radius: 5px; padding: 2px 6px; white-space: nowrap; }
.kb-count { font-size: 12px; }
.doc-list { padding: 6px 10px 8px 34px; display: flex; flex-direction: column; gap: 2px; }
.doc-check { display: flex; align-items: center; gap: 8px; padding: 4px 0; cursor: pointer; font-size: 12px; }
.doc-check:hover { color: var(--primary); }
.doc-check input { width: 14px; height: 14px; }
.perm-foot { display: flex; justify-content: space-between; align-items: center; padding-top: 12px; border-top: 1px solid var(--line-soft); flex-shrink: 0; }
.field label { display: block; font-size: 13px; font-weight: 600; margin-bottom: 6px; }

.head-title { display: flex; align-items: center; gap: 9px; font-size: 23px; font-weight: 750; }
.head-title svg { color: var(--primary); }

@media (max-width: 1100px) { .token-columns { grid-template-columns: 1fr; height: auto; } .perm-card { min-height: 420px; } }
@media (max-width: 640px) {
  .toolbar { grid-template-columns: 1fr; gap: 10px; }
  .toolbar .create-btn, .toolbar .mcp-btn { justify-self: stretch; width: 100%; }
  .toolbar .search { width: 100%; }
}
</style>
