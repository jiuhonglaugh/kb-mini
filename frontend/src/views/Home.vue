<template>
  <div>
    <div class="page-head">
      <div>
        <h1 class="head-title"><BookOpen :size="23" /> 我的知识库</h1>
        <p class="t2">管理你的知识库，上传文档并进行召回测试</p>
      </div>
    </div>

    <!-- 搜索框 + 空间筛选 + 新建按钮 -->
    <div class="toolbar">
      <div class="search-box">
        <span class="search-ico">⌕</span>
        <input v-model="keyword" placeholder="搜索知识库名称或描述…" />
        <button v-if="keyword" class="search-clear" @click="keyword = ''" title="清空">×</button>
      </div>
      <div class="space-filter">
        <button :class="{ active: spaceFilter === 'all' }" @click="spaceFilter = 'all'">全部</button>
        <button :class="{ active: spaceFilter === 'personal' }" @click="spaceFilter = 'personal'">👤 个人知识库</button>
        <button :class="{ active: spaceFilter === 'team' }" @click="spaceFilter = 'team'">🏢 团队知识库</button>
      </div>
      <button class="primary create-btn" @click="openCreate">＋ 新建知识库</button>
    </div>

    <template v-if="groups.length">
      <div v-for="g in groups" :key="g.key" class="kb-group">
        <div class="group-head">
          <span class="group-icon">{{ g.icon }}</span>
          <h2>{{ g.title }}</h2>
          <span class="tag">{{ g.items.length }} 库</span>
        </div>
        <div class="kb-grid">
          <div v-for="kb in g.items" :key="kb.id" class="card kb-card">
            <div class="kb-top">
              <div class="kb-icon">▤</div>
              <div class="row" style="gap:8px">
                <button v-if="canManageKb(kb)" @click="openEdit(kb)" title="编辑知识库">✎ 编辑</button>
                <button v-if="canManageKb(kb)" class="danger kb-del" @click="remove(kb)" title="删除知识库">🗑 删除</button>
              </div>
            </div>
            <router-link :to="`/kb/${kb.id}`" class="kb-name">{{ kb.name }}</router-link>
            <div class="kb-desc">{{ kb.description || '暂无描述' }}</div>
            <div class="kb-stats">
              <span
                class="tag space-tag"
                :class="kb.team_id ? 'space-team' : 'space-personal'"
                :title="kb.team_id ? (kb.team_name || '团队库') + ' · 团队知识库' : '个人知识库'"
              >
                <span class="tag-txt">{{ kb.team_id ? '🏢 ' + (kb.team_name || '团队库') + ' · 团队知识库' : '👤 个人知识库' }}</span>
              </span>
              <span class="tag">📄 {{ kb.doc_count }} 文档</span>
              <span class="tag">🧩 {{ kb.chunk_count }} 切块</span>
            </div>
            <div class="kb-foot">
              <span class="kb-foot-info" :title="`${kb.embed_model} · ${kb.embed_dim}维`">{{ kb.embed_model }} · {{ kb.embed_dim }}维<template v-if="kb.embed_profile_name"> · {{ kb.embed_profile_name }}</template></span>
              <router-link :to="`/kb/${kb.id}`" class="enter">进入 →</router-link>
            </div>
            <div v-if="kb.needs_reindex" class="reindex-badge">⚠ 接口已变更，需重建索引后检索</div>
          </div>
        </div>
      </div>
    </template>
    <div v-else class="card empty">
      <div class="emoji">{{ keyword ? '🔍' : '📚' }}</div>
      <div>{{ keyword ? '没有匹配的知识库' : '还没有知识库，新建一个并上传文档就能开始检索与问答' }}</div>
      <div v-if="!keyword" class="steps">
        <div class="step"><b>1</b><span>新建知识库，选好向量化接口（个人 / 团队接口均可）</span></div>
        <div class="step"><b>2</b><span>进入知识库上传 PDF / Word / Markdown 等文档，自动解析、切块并向量化</span></div>
        <div class="step"><b>3</b><span>到「测试问答」检索验证效果，满意后到「检索评测」固化问题集持续对比</span></div>
      </div>
      <div class="empty-actions">
        <button v-if="keyword" class="secondary" @click="keyword = ''">清空搜索</button>
        <button v-else class="primary" @click="openCreate">＋ 新建知识库</button>
      </div>
    </div>

    <!-- 新建知识库弹窗 -->
    <transition name="modal">
      <div v-if="showCreate" class="modal-mask" @click.self="closeCreate">
        <div class="modal kb-modal">
          <h3>{{ editing ? '编辑知识库' : '新建知识库' }}</h3>
          <div v-if="optionsLoading" class="form-loading">正在加载最新配置…</div>
          <form v-else @submit.prevent="create">
            <div class="field">
              <label>名称 <span class="req">*</span></label>
              <input v-model="form.name" placeholder="例如：产品文档库" autofocus />
            </div>
            <div class="field">
              <label>描述</label>
              <textarea v-model="form.description" placeholder="简单说明这个知识库的用途（可选）" rows="3"></textarea>
            </div>
            <div v-if="!editing && creatableTeams.length" class="field">
              <label>归属空间</label>
              <select v-model="form.team_id" @change="onTeamChange">
                <option :value="null">👤 个人空间（仅自己可见）</option>
                <option v-for="t in creatableTeams" :key="t.id" :value="t.id">🏢 {{ t.name }}（团队知识库）</option>
              </select>
              <div class="hint">创建团队知识库后，你自动成为该库授权人，可在「团队与权限」中分配成员与文档权限。</div>
            </div>
            <div v-if="!editing && form.team_id" class="field-row">
              <div class="field">
                <label>成员默认访问档位</label>
                <select v-model="form.default_access">
                  <option value="read">read · 可查看、不可改</option>
                  <option value="snippet">snippet · 仅问答片段</option>
                  <option value="edit">edit · 可编辑</option>
                  <option value="none">none · 仅点名授权</option>
                </select>
              </div>
              <div class="field">
                <label>成员默认下载</label>
                <select v-model="form.default_allow_download">
                  <option :value="false">禁止（推荐）</option>
                  <option :value="true">允许</option>
                </select>
              </div>
            </div>
            <div class="field-row kb-inline-row">
              <div class="field">
                <label>向量化接口 <span class="req">*</span></label>
                <select v-model="form.embed_profile_id">
                  <option v-if="!activeProfiles.length" :value="null" disabled>暂无可用接口</option>
                  <option v-for="p in activeProfiles" :key="p.id" :value="p.id">
                    {{ p.name }} · {{ p.model || '自动探测' }}{{ p.is_default ? '（默认）' : '' }}
                  </option>
                </select>
                <div v-if="usingTeamProfiles" class="hint">
                  团队知识库只能绑定本团队的向量化接口（团队 owner/admin 在「模型接口」页选择该团队后维护）{{ activeProfiles.length ? '' : '；该团队暂无团队接口，创建时会自动生成一个团队默认接口' }}
                </div>
                <div v-else class="hint">{{ editing ? '换接口后需重建索引' : '创建后绑定，不可随意更换' }}</div>
              </div>
              <div class="field">
                <label>切块大小</label>
                <input v-model.number="form.chunk_size" type="number" min="100" max="4000" placeholder="默认 500" />
                <div class="hint">每块字符数</div>
              </div>
              <div class="field">
                <label>重叠</label>
                <input v-model.number="form.chunk_overlap" type="number" min="0" placeholder="默认 80" />
                <div class="hint">相邻块重叠字符数</div>
              </div>
            </div>
            <div class="field-row kb-inline-row">
              <div class="field">
                <label>重排序接口（按库绑定）</label>
                <select v-model="form.rerank_profile_id">
                  <option :value="null">跟随默认（团队默认 → 个人默认）</option>
                  <option v-for="p in activeRerankProfiles" :key="p.id" :value="p.id">
                    {{ p.name }} · {{ p.model || '自动探测' }}{{ p.is_default ? '（默认）' : '' }}
                  </option>
                </select>
                <div class="hint">{{ usingTeamProfiles ? '团队库仅可绑定本团队重排接口' : '选中后本库优先使用该接口，不受全局默认影响' }}</div>
              </div>
              <div class="field">
                <label>候选池倍率（覆盖全局）</label>
                <input v-model.number="form.rerank_candidate_multiplier" type="number" min="0" max="10" placeholder="留空用全局默认" />
                <div class="hint">1~10；留空/0 表示沿用全局设置</div>
              </div>
              <div class="field">
                <label>精排过滤线（覆盖全局）</label>
                <input v-model.number="form.rerank_min_score" type="number" step="0.05" min="-1" max="1" placeholder="留空用全局默认" />
                <div class="hint">0~1；留空或 -1 表示沿用全局设置</div>
              </div>
            </div>
            <div class="field">
              <label>按文件类型配置解析与切块方法</label>
              <div class="type-config-table">
                <table>
                  <thead>
                    <tr>
                      <th class="tc-type">文本类型</th>
                      <th>解析方法</th>
                      <th>切块方法</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="t in ALL_TYPES" :key="t">
                      <td class="tc-type"><FileText :size="12" /> {{ t }} <em>{{ TYPE_HINT[t] }}</em></td>
                      <td>
                        <select v-model="form.parse_method_map[t]" class="tc-sel">
                          <option value="">系统内置</option>
                          <option v-for="m in methodsForType(parseMethods, t)" :key="m.id" :value="m.id">{{ m.name }}</option>
                        </select>
                      </td>
                      <td>
                        <select v-model="form.chunk_method_map[t]" class="tc-sel">
                          <option value="">系统内置</option>
                          <option v-for="m in methodsForType(chunkMethods, t)" :key="m.id" :value="m.id">{{ m.name }}</option>
                        </select>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div class="hint">解析在切块之前执行，把文件字节转成文本；每列只列支持该文件类型的方法。留空默认走系统内置，执行失败会自动回退，不影响入库。</div>
            </div>
            <div v-if="error" class="err">{{ error }}</div>
            <div class="modal-actions">
              <button type="button" class="secondary" @click="closeCreate">取消</button>
              <button type="submit" class="primary" :disabled="busy || !form.name.trim() || creating">
                {{ busy ? (editing ? '保存中…' : '创建中…') : (editing ? '保存修改' : '创建') }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onActivated } from 'vue'
import { BookOpen, FileText } from 'lucide-vue-next'
import { get, post, put, del, toast, askConfirm } from '../api'
import { authState } from '../store'
import { ALL_TYPES, TYPE_HINT, methodsForType } from '../filetypes'

const kbs = ref([])
const keyword = ref('')
const spaceFilter = ref('all')
const allTeams = ref([])
const showCreate = ref(false)
const editing = ref(false)
const editId = ref(null)
const error = ref('')
const busy = ref(false)
const creating = ref(false)

const form = ref({ name: '', description: '', chunk_size: null, chunk_overlap: null, embed_profile_id: null, rerank_profile_id: null, rerank_candidate_multiplier: null, rerank_min_score: null, chunk_method_id: '', chunk_method_map: {}, parse_method_map: {}, team_id: null, default_access: 'read', default_allow_download: false })
const creatableTeams = ref([])
const profiles = ref([])
const teamProfiles = ref([])
const rerankProfiles = ref([])
const teamRerankProfiles = ref([])
const editTeamId = ref(null)
const chunkMethods = ref([])
const parseMethods = ref([])
const forceRebind = ref(false)
const optionsLoading = ref(false)

function canManageKb(kb) {
  const u = authState.user
  return !!u && (u.is_admin || kb.owner_id === u.id)
}
async function load() {
  const [list, teams] = await Promise.all([
    get('/api/kbs'),
    get('/api/teams').then(r => r.items || []).catch(() => []),
  ])
  kbs.value = list || []
  allTeams.value = teams
  creatableTeams.value = teams.filter(t => t.can_create_kb)
}
onMounted(load)
onActivated(load)

// 弹窗专用选项：真正打开新建/编辑弹窗时才请求，保证拿到最新数据。
// 页面初次进入不再预取这些，既避免数据陈旧，也减少无用请求。
async function loadFormOptions() {
  optionsLoading.value = true
  try {
    const [p, rr, cm, pm] = await Promise.all([
      get('/api/profiles/embedding').catch(() => []),
      get('/api/profiles/rerank').catch(() => []),
      get('/api/chunk-methods').then(r => r?.methods || []).catch(() => []),
      get('/api/parse-methods').then(r => r?.methods || []).catch(() => []),
    ])
    profiles.value = p || []
    rerankProfiles.value = rr || []
    chunkMethods.value = cm
    parseMethods.value = pm
  } finally {
    optionsLoading.value = false
  }
}

const filtered = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  let list = kbs.value
  if (kw) {
    list = list.filter(kb =>
      (kb.name || '').toLowerCase().includes(kw) ||
      (kb.description || '').toLowerCase().includes(kw) ||
      (kb.team_name || '').toLowerCase().includes(kw)
    )
  }
  if (spaceFilter.value === 'personal') return list.filter(kb => !kb.team_id)
  if (spaceFilter.value === 'team') return list.filter(kb => !!kb.team_id)
  return list
})

// 明确区分个人空间与团队空间，团队库按所在团队分组展示
const groups = computed(() => {
  const personal = filtered.value.filter(k => !k.team_id)
  const teamKbs = filtered.value.filter(k => !!k.team_id)
  const out = []
  if (personal.length) {
    out.push({ key: 'personal', icon: '👤', title: '个人知识库（仅自己可见）', items: personal })
  }
  const byTeam = new Map()
  for (const kb of teamKbs) {
    const tid = kb.team_id
    if (!byTeam.has(tid)) {
      const name = kb.team_name || allTeams.value.find(t => t.id === tid)?.name || `团队 #${tid}`
      byTeam.set(tid, { key: `t${tid}`, icon: '🏢', title: `${name} · 团队知识库`, items: [] })
    }
    byTeam.get(tid).items.push(kb)
  }
  return out.concat([...byTeam.values()])
})


function defaultProfileId(list) {
  const arr = Array.isArray(list) ? list : profiles.value
  const d = arr.find(p => p.is_default)
  return d ? d.id : (arr[0]?.id ?? null)
}

// 团队库建库/改绑只能选团队接口；个人库用个人接口
const usingTeamProfiles = computed(() => (editing.value ? !!editTeamId.value : !!form.value.team_id))
const activeProfiles = computed(() => (usingTeamProfiles.value ? teamProfiles.value : profiles.value))
const activeRerankProfiles = computed(() => (usingTeamProfiles.value ? teamRerankProfiles.value : rerankProfiles.value))

async function loadTeamProfiles(teamId) {
  if (!teamId) { teamProfiles.value = []; teamRerankProfiles.value = []; return }
  const [ep, rp] = await Promise.all([
    get(`/api/teams/${teamId}/profiles/embedding`).catch(() => []),
    get(`/api/teams/${teamId}/profiles/rerank`).catch(() => []),
  ])
  teamProfiles.value = ep || []
  teamRerankProfiles.value = rp || []
}
async function onTeamChange() {
  if (editing.value) return
  if (!form.value.team_id) {
    teamProfiles.value = []
    teamRerankProfiles.value = []
    form.value.embed_profile_id = defaultProfileId(profiles.value)
    form.value.rerank_profile_id = null
    return
  }
  await loadTeamProfiles(form.value.team_id)
  form.value.embed_profile_id = defaultProfileId(teamProfiles.value)
  form.value.rerank_profile_id = null
}

// 为所有文件类型补齐键并默认空串，使下拉框匹配 <option value=""> 显示「系统内置」
function fullMethodMap(source) {
  const m = {}
  for (const t of ALL_TYPES) m[t] = (source && source[t]) || ''
  return m
}

// 新建知识库时按用户设定的默认方法预填（types 为空视为支持全部；无默认则全走系统内置）
function defaultMethodMap(methods) {
  const map = {}
  for (const t of ALL_TYPES) map[t] = ''
  const dm = (methods || []).find(m => m.is_default && !m.is_builtin && m.enabled !== false && (m.code || m.committedCode))
  if (dm) {
    const types = Array.isArray(dm.types) ? dm.types : []
    for (const t of ALL_TYPES) {
      if (!types.length || types.includes(t)) map[t] = dm.id
    }
  }
  return map
}

async function openCreate() {
  error.value = ''
  editing.value = false
  editId.value = null
  forceRebind.value = false
  showCreate.value = true
  editTeamId.value = null
  teamProfiles.value = []
  teamRerankProfiles.value = []
  await loadFormOptions()
  form.value = {
    name: '', description: '', chunk_size: null, chunk_overlap: null,
    embed_profile_id: defaultProfileId(profiles.value),
    rerank_profile_id: null, rerank_candidate_multiplier: null, rerank_min_score: null,
    chunk_method_id: '',
    chunk_method_map: defaultMethodMap(chunkMethods.value),
    parse_method_map: defaultMethodMap(parseMethods.value),
    team_id: null, default_access: 'read', default_allow_download: false,
  }
}
async function openEdit(kb) {
  error.value = ''
  editing.value = true
  editId.value = kb.id
  forceRebind.value = false
  showCreate.value = true
  editTeamId.value = kb.team_id || null
  await loadFormOptions()
  if (editTeamId.value) await loadTeamProfiles(editTeamId.value)
  form.value = {
    name: kb.name,
    description: kb.description || '',
    chunk_size: kb.chunk_size ?? null,
    chunk_overlap: kb.chunk_overlap ?? null,
    chunk_method_id: kb.chunk_method_id || '',
    chunk_method_map: fullMethodMap(kb.chunk_method_map),
    parse_method_map: fullMethodMap(kb.parse_method_map),
    embed_profile_id: kb.embed_profile_id ?? defaultProfileId(editTeamId.value ? teamProfiles.value : profiles.value),
    rerank_profile_id: kb.rerank_profile_id ?? null,
    rerank_candidate_multiplier: kb.rerank_candidate_multiplier ?? null,
    rerank_min_score: kb.rerank_min_score ?? null,
  }
}
function closeCreate() { showCreate.value = false }

function _numOr(v, clearVal) {
  if (v === '' || v === null || v === undefined) return clearVal
  const n = Number(v)
  return Number.isFinite(n) ? n : clearVal
}
function buildPayload() {
  const payload = {
    name: form.value.name.trim(),
    description: form.value.description.trim(),
    embed_profile_id: form.value.embed_profile_id,
  }
  if (editing.value) {
    // 编辑时显式提交，0 / 0 / -1 表示清空绑定或覆盖、回退默认与全局
    payload.rerank_profile_id = form.value.rerank_profile_id || 0
    payload.rerank_candidate_multiplier = _numOr(form.value.rerank_candidate_multiplier, 0)
    payload.rerank_min_score = _numOr(form.value.rerank_min_score, -1)
  } else {
    if (form.value.rerank_profile_id) payload.rerank_profile_id = form.value.rerank_profile_id
    const m = _numOr(form.value.rerank_candidate_multiplier, 0)
    if (m > 0) payload.rerank_candidate_multiplier = m
    const s = _numOr(form.value.rerank_min_score, -1)
    if (s >= 0) payload.rerank_min_score = s
  }
  if (form.value.chunk_size) payload.chunk_size = form.value.chunk_size
  if (form.value.chunk_overlap !== null && form.value.chunk_overlap !== '') payload.chunk_overlap = form.value.chunk_overlap
  payload.chunk_method_id = form.value.chunk_method_id || ''
  // 只保留有值（选了方法）的类型；空值类型留空走系统默认
  const map = {}
  for (const [t, mid] of Object.entries(form.value.chunk_method_map || {})) {
    if (mid) map[t] = mid
  }
  payload.chunk_method_map = map
  // 解析方法绑定：只保留有值的类型
  const pmap = {}
  for (const [t, pid] of Object.entries(form.value.parse_method_map || {})) {
    if (pid) pmap[t] = pid
  }
  payload.parse_method_map = pmap
  if (forceRebind.value) payload.force_rebind = true
  if (!editing.value && form.value.team_id) {
    payload.team_id = form.value.team_id
    payload.visibility = 'team'
    payload.default_access = form.value.default_access
    payload.default_allow_download = form.value.default_allow_download
  }
  return payload
}

async function submitCreate() {
  const payload = buildPayload()
  await (editing.value ? put(`/api/kbs/${editId.value}`, payload) : post('/api/kbs', payload))
}

async function create() {
  error.value = ''
  if (!form.value.name.trim()) { error.value = '请输入知识库名称'; return }
  if (!editing.value && !form.value.team_id && !form.value.embed_profile_id) { error.value = '请选择向量化接口'; return }
  if (creating.value) return
  creating.value = true
  busy.value = true
  try {
    await submitCreate()
    await load()
    closeCreate()
    toast(editing.value ? '知识库已更新' : '知识库已创建', 'success')
  } catch (e) {
    // 换接口导致向量空间变化时，给强制修改权限
    if (editing.value && e.status === 409 && /不一致|模型|接口|不兼容/.test(e.message || '')) {
      const ok = await askConfirm(
        (e.message || '') + '。继续将强制更换接口，并把该知识库标记为需要重建索引（重建后检索才准确）。是否继续？',
        '强制更换向量化接口', '强制更换', true,
      )
      if (ok) {
        forceRebind.value = true
        await submitCreate()
        await load()
        closeCreate()
        toast('已强制更换接口，请到知识库中对文档重建索引', 'success')
        return
      }
    }
    error.value = e.message
  } finally {
    creating.value = false
    busy.value = false
  }
}

async function remove(kb) {
  if (!await askConfirm(`删除知识库「${kb.name}」？其中的文档和向量将一并删除，此操作不可恢复。`, '删除知识库')) return
  try {
    await del(`/api/kbs/${kb.id}`)
    await load()
    toast('已删除', 'success')
  } catch {}
}
</script>

<style scoped>
.page-head { margin-bottom: 22px; }
.page-head h1 { font-size: 23px; font-weight: 750; display: flex; align-items: center; gap: 9px; }
.head-title svg { color: var(--primary); }
@media (max-width: 640px) { .toolbar { flex-wrap: wrap; } .search-box { max-width: none; width: 100%; } }

.toolbar { display: flex; gap: 12px; align-items: center; margin-bottom: 20px; }
.search-box { position: relative; flex: 1; max-width: 520px; }
.search-ico { position: absolute; left: 14px; top: 50%; transform: translateY(-52%); font-size: 20px; color: #9aa2b5; pointer-events: none; line-height: 1; }
.search-box input { padding-left: 42px; padding-right: 36px; height: 42px; }
.search-clear { position: absolute; right: 8px; top: 50%; transform: translateY(-50%); border: none; background: transparent; color: #9aa2b5; font-size: 20px; padding: 0 6px; }
.search-clear:hover { color: var(--text); background: transparent; }
.create-btn { height: 42px; padding: 0 18px; white-space: nowrap; }
/* 分段筛选：底槽加深 + 选中项用主色渐变填充（原先是白底叠浅灰底，几乎看不出选中） */
.space-filter { display: inline-flex; gap: 4px; background: var(--bg-2); border: 1px solid var(--line); padding: 4px; border-radius: 11px; }
.space-filter button { border: none; background: transparent; padding: 6px 14px; border-radius: 8px; font-size: 12.5px; font-weight: 600; color: var(--text-2); white-space: nowrap; }
.space-filter button:not(.active):hover:not(:disabled) { background: rgba(79,70,229,.09); transform: none; color: var(--text); }
.space-filter button.active,
.space-filter button.active:hover:not(:disabled) { background: linear-gradient(135deg, var(--primary), var(--primary-2)); color: #fff; box-shadow: 0 3px 10px rgba(79,70,229,.32); }

.kb-group { margin-bottom: 24px; }
.group-head { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
.group-head h2 { font-size: 15px; margin: 0; color: var(--text); font-weight: 700; }
.group-head .tag { font-size: 11.5px; }
.kb-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 18px; }
.kb-stats .tag.space-team { background: rgba(255,255,255,.3); box-shadow: inset 0 0 0 1px rgba(255,255,255,.5); font-weight: 700; }
.kb-stats .tag.space-personal { background: rgba(255,255,255,.12); }
.kb-card { margin-bottom: 0; display: flex; flex-direction: column; color: #fff; border-color: transparent; background: linear-gradient(140deg, #7c6ef0, #9b7bf5 55%, #b39bf8); text-shadow: 0 1px 2px rgba(70,35,140,.28); transition: transform .18s, box-shadow .18s; }
.kb-card:hover { transform: translateY(-4px); box-shadow: 0 10px 24px rgba(49,46,129,.3), 0 20px 48px rgba(49,46,129,.22); }
.kb-top { display: flex; justify-content: space-between; align-items: flex-start; }
.kb-icon { width: 42px; height: 42px; border-radius: 11px; background: rgba(255,255,255,.18); box-shadow: inset 0 0 0 1px rgba(255,255,255,.25); color: #fff; display: flex; align-items: center; justify-content: center; font-size: 20px; }
.kb-top button { background: rgba(255,255,255,.14); border-color: transparent; color: #fff; }
.kb-top button:hover:not(:disabled) { background: rgba(255,255,255,.26); color: #fff; border-color: transparent; }
.kb-del { padding: 5px 10px; font-size: 12px; }
.kb-name { font-size: 17px; font-weight: 700; margin: 14px 0 6px; color: #fff; word-break: break-word; }
.kb-name:hover { color: #fff; text-decoration: underline; }
.kb-desc { color: rgba(255,255,255,.72); font-size: 13px; min-height: 20px; margin-bottom: 12px; flex: 1; word-break: break-word; }
.kb-stats { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 14px; min-width: 0; }
.kb-stats .tag { background: rgba(255,255,255,.16); color: #fff; max-width: 100%; min-width: 0; box-sizing: border-box; }
.kb-stats .tag .tag-txt { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.kb-foot { display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 12px; color: rgba(255,255,255,.72); border-top: 1px solid rgba(255,255,255,.15); padding-top: 12px; }
.kb-foot-info { min-width: 0; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.enter { color: #fff; font-weight: 600; flex-shrink: 0; white-space: nowrap; }
.reindex-badge { margin-top: 8px; font-size: 12px; color: #fff; background: rgba(217,119,6,.6); border: 1px solid rgba(253,227,167,.35); border-radius: 8px; padding: 6px 9px; }

/* 新建弹窗表单 */
.form-loading { padding: 30px 10px; text-align: center; color: var(--muted); font-size: 13px; }
.field { margin-bottom: 16px; }
.field label { display: block; margin-bottom: 6px; }
.req { color: var(--danger); }
.field-row { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.kb-inline-row { grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr) minmax(0, 1fr); gap: 12px; }
.kb-modal { max-width: 760px; }
.type-config-table { max-height: 260px; overflow-y: auto; border: 1px solid var(--line); border-radius: 8px; }
.type-config-table table { width: 100%; border-collapse: collapse; }
.type-config-table th { position: sticky; top: 0; background: var(--bg-2); z-index: 2; font-size: 12px; padding: 8px 10px; text-align: left; }
.type-config-table td { padding: 5px 10px; border-bottom: 1px solid var(--line-soft); vertical-align: middle; }
.type-config-table tr:last-child td { border-bottom: none; }
/* tc-type 保持 table-cell（不用 display:flex），否则下划线不对齐且 sticky 表头失效 */
.type-config-table .tc-type { width: 150px; font-size: 12px; color: var(--text); white-space: nowrap; }
.type-config-table .tc-type svg { vertical-align: middle; margin-right: 3px; }
.type-config-table .tc-type em { font-style: normal; color: var(--text-2); font-size: 10.5px; margin-left: 4px; }
.type-config-table .tc-sel { width: 100%; padding: 6px 26px 6px 8px; font-size: 12px; }
.modal-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 22px; }
.modal-enter-active, .modal-leave-active { transition: opacity .2s; }
.modal-enter-active .modal, .modal-leave-active .modal { transition: transform .2s; }
.modal-enter-from, .modal-leave-to { opacity: 0; }
.modal-enter-from .modal, .modal-leave-to .modal { transform: translateY(12px) scale(.98); }

.steps { display: flex; flex-direction: column; gap: 8px; max-width: 520px; margin: 14px auto 0; text-align: left; }
.step { display: flex; align-items: flex-start; gap: 10px; font-size: 13px; color: var(--text-2); line-height: 1.55; }
.step b { flex: none; width: 20px; height: 20px; border-radius: 50%; background: var(--primary-soft); color: var(--primary); display: inline-flex; align-items: center; justify-content: center; font-size: 12px; }
</style>
