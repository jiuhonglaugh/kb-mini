<template>
  <div class="perm-mask" @click.self="$emit('close')">
    <div class="perm-modal">
      <div class="perm-head">
        <div>
          <h3>🔒 权限管理 · {{ kb?.name }}</h3>
          <div class="hint">
            <template v-if="kb?.team_id">团队库 · 由库创建者（#{{ kb.owner_id }}）及管理员管理授权</template>
            <template v-else>个人库 · 仅创建者可见；转入团队后可配置成员权限</template>
          </div>
        </div>
        <button class="ghost" @click="$emit('close')">✕</button>
      </div>

      <div class="perm-tabs">
        <button class="ptab" :class="{ active: tab === 'kb' }" @click="tab = 'kb'">库级权限</button>
        <button class="ptab" :class="{ active: tab === 'doc' }" @click="tab = 'doc'">文档级例外</button>
        <button class="ptab" :class="{ active: tab === 'mine' }" @click="tab = 'mine'">我的有效权限</button>
      </div>

      <div class="perm-body">
        <!-- ============ 库级权限 ============ -->
        <template v-if="tab === 'kb'">
          <div v-if="!canManage" class="empty" style="padding:30px">仅该知识库创建者或管理员可管理权限。你当前的有效权限见「我的有效权限」。</div>
          <template v-else>
            <div class="perm-block" v-if="kb?.team_id">
              <h4>默认规则（团队内成员继承）</h4>
              <div class="default-grid">
                <div class="field">
                  <label>可见范围</label>
                  <select v-model="defaultForm.visibility">
                    <option value="team">团队可见（默认继承团队档位）</option>
                    <option value="restricted">仅指定成员（默认无权，靠 ACL 放行）</option>
                    <option value="private">仅创建者</option>
                  </select>
                </div>
                <div class="field">
                  <label>成员默认访问档位</label>
                  <select v-model="defaultForm.default_access">
                    <option v-for="l in LEVELS" :key="l.key" :value="l.key">{{ l.key }} · {{ l.label }}</option>
                  </select>
                </div>
                <div class="field">
                  <label>成员默认下载</label>
                  <select v-model="defaultForm.default_allow_download">
                    <option :value="false">禁止（推荐）</option>
                    <option :value="true">允许</option>
                  </select>
                </div>
                <div class="field save-field">
                  <button class="primary" @click="saveDefaults" :disabled="savingDefaults">{{ savingDefaults ? '保存中…' : '保存默认规则' }}</button>
                </div>
              </div>
              <p class="hint">可见范围选「仅指定成员」时，需在下方库级 ACL 或「文档级例外」中为指定人授权；团队创建者本人始终拥有 manage 权限。</p>
            </div>
            <div v-else class="perm-block">
              <div class="notice">个人知识库仅创建者本人可见，不支持成员授权。可到「团队与权限」页把该库转入团队后再配置。</div>
            </div>

            <div class="perm-block" v-if="kb?.team_id">
              <div class="block-head">
                <h4>成员库级 ACL（覆盖默认规则）</h4>
                <div class="row" style="gap:8px">
                  <select v-if="isAdmin" v-model="memberSource" class="mini-select" @change="rebuildMatrix">
                    <option value="team">团队成员</option>
                    <option value="all">全部用户</option>
                  </select>
                  <button class="primary" @click="saveKbAcl" :disabled="savingAcl">{{ savingAcl ? '保存中…' : '保存矩阵' }}</button>
                </div>
              </div>
              <p class="hint">「继承默认」表示不写例外；设为具体档位或下载开关后即覆盖该成员的默认权限。撤销例外即恢复继承。</p>
              <div class="table-scroll" v-if="matrix.length">
                <table>
                  <thead><tr><th>成员</th><th>团队角色</th><th>访问档位</th><th>下载开关</th><th>状态</th><th style="text-align:right">操作</th></tr></thead>
                  <tbody>
                    <tr v-for="row in matrix" :key="row.user_id">
                      <td><b>{{ row.username }}</b> <span class="muted">#{{ row.user_id }}</span></td>
                      <td><span class="tag" :class="row.role ? '' : 'amber'">{{ row.role ? roleLabel(row.role) : '非团队成员' }}</span></td>
                      <td>
                        <select v-model="row.level" class="mini-select">
                          <option value="inherit">继承默认</option>
                          <option v-for="l in LEVELS" :key="l.key" :value="l.key">{{ l.key }} · {{ l.label }}</option>
                        </select>
                      </td>
                      <td>
                        <select v-model="row.download" class="mini-select">
                          <option value="inherit">继承</option>
                          <option value="1">允许下载</option>
                          <option value="0">禁止下载</option>
                        </select>
                      </td>
                      <td>
                        <span class="tag" v-if="row.level !== 'inherit' || row.download !== 'inherit'">已定制</span>
                        <span v-else class="muted">继承</span>
                      </td>
                      <td style="text-align:right">
                        <button class="danger" :disabled="row.level === 'inherit' && row.download === 'inherit'" @click="revokeKbAcl(row)">撤销</button>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div v-else class="empty" style="padding:18px">暂无可配置成员</div>
            </div>
          </template>
        </template>

        <!-- ============ 文档级例外 ============ -->
        <template v-else-if="tab === 'doc'">
          <div v-if="!canManage" class="empty" style="padding:30px">仅该知识库创建者或管理员可管理文档 ACL。</div>
          <template v-else>
            <div class="perm-block">
              <h4>给指定成员授权文档（固定的人对固定文档）</h4>
              <div class="grant-grid">
                <div class="field">
                  <label>被授权人</label>
                  <select v-model="grant.userId">
                    <option :value="null">请选择成员</option>
                    <option v-for="u in candidateUsers" :key="u.id" :value="u.id">{{ u.username }}（#{{ u.id }}）</option>
                  </select>
                </div>
                <div class="field">
                  <label>访问档位</label>
                  <select v-model="grant.level">
                    <option v-for="l in LEVELS" :key="l.key" :value="l.key">{{ l.key }} · {{ l.label }}</option>
                    <option value="none">none · 显式拒绝</option>
                  </select>
                </div>
                <div class="field">
                  <label>下载开关</label>
                  <select v-model="grant.download">
                    <option value="inherit">跟随档位</option>
                    <option value="1">允许下载</option>
                    <option value="0">禁止下载</option>
                  </select>
                </div>
              </div>
              <div class="doc-picker">
                <div class="row" style="margin-bottom:8px">
                  <input v-model="docKeyword" placeholder="搜索文件名…" class="doc-search" />
                  <span class="hint">已选 {{ grant.docIds.length }} 篇</span>
                  <div class="spacer"></div>
                  <button class="ghost" @click="selectFilteredDocs">全选筛选结果</button>
                  <button class="ghost" @click="grant.docIds = []">清空选择</button>
                </div>
                <div class="doc-list">
                  <label v-for="d in filteredDocs" :key="d.id" class="doc-item">
                    <input type="checkbox" :checked="grant.docIds.includes(d.id)" @change="toggleDoc(d.id)" />
                    <span>{{ d.filename }}</span>
                  </label>
                  <div v-if="!filteredDocs.length" class="empty" style="padding:16px">该知识库暂无已就绪文档</div>
                </div>
              </div>
              <div class="row" style="margin-top:12px">
                <button class="primary" @click="applyDocAcl" :disabled="!grant.userId || !grant.docIds.length || savingDoc">保存文档授权</button>
                <span class="hint">授权后立即生效；撤权后浏览器无法再下载已缓存之外的原文。</span>
              </div>
            </div>

            <div class="perm-block">
              <div class="block-head">
                <h4>已有文档级例外（{{ docAcl.length }} 条）</h4>
                <button class="ghost" @click="loadDocAcl">刷新</button>
              </div>
              <div class="table-scroll" v-if="docAcl.length">
                <table>
                  <thead><tr><th>文档</th><th>成员</th><th>档位</th><th>下载</th><th style="text-align:right">操作</th></tr></thead>
                  <tbody>
                    <tr v-for="(a, i) in docAcl" :key="i">
                      <td>{{ a.filename }}</td>
                      <td>{{ a.username }} <span class="muted">#{{ a.user_id }}</span></td>
                      <td><span class="tag" :class="a.access_level === 'none' ? 'red' : ''">{{ a.access_level }}</span></td>
                      <td>{{ a.allow_download === null || a.allow_download === undefined ? '跟随' : (a.allow_download ? '允许' : '禁止') }}</td>
                      <td style="text-align:right"><button class="danger" @click="revokeDocAcl(a)">撤销</button></td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div v-else class="empty" style="padding:18px">暂无文档级例外，成员均按库级权限访问</div>
            </div>
          </template>
        </template>

        <!-- ============ 我的有效权限 ============ -->
        <template v-else>
          <div class="perm-block">
            <h4>我在该知识库的有效权限</h4>
            <div class="mine-row">
              <span class="tag big">{{ access?.level || '—' }}</span>
              <span class="hint">来源：{{ access?.source || '—' }}</span>
            </div>
            <div class="ability-grid">
              <div v-for="a in ABILITIES" :key="a.key" class="ability" :class="{ on: access?.[a.key] }">
                <span>{{ access?.[a.key] ? '✅' : '⛔' }}</span>
                <div><b>{{ a.label }}</b><div class="hint">{{ a.desc }}</div></div>
              </div>
            </div>
          </div>
          <div class="perm-block">
            <h4>权限判定优先级与档位说明</h4>
            <p class="hint">显式 deny（none） ＞ 文档级 ACL ＞ 库级 ACL ＞ 团队角色默认。API Token 的最终范围 = 人员有效权限 ∩ Token 文档白名单。</p>
            <div class="table-scroll">
              <table>
                <thead><tr><th>档位</th><th>检索/问答</th><th>列表与全文预览</th><th>下载原文</th><th>上传/编辑/重建</th><th>成员与权限管理</th></tr></thead>
                <tbody>
                  <tr v-for="l in LEVELS" :key="l.key">
                    <td><b>{{ l.key }}</b> · {{ l.label }}</td>
                    <td>{{ RANK[l.key] >= 1 ? '✅' : '—' }}</td>
                    <td>{{ RANK[l.key] >= 2 ? '✅' : '—' }}</td>
                    <td>{{ RANK[l.key] >= 2 ? '由下载开关决定' : '—' }}</td>
                    <td>{{ RANK[l.key] >= 3 ? '✅' : '—' }}</td>
                    <td>{{ RANK[l.key] >= 4 ? '✅' : '—' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted } from 'vue'
import { authState } from '../store'
import { get, post, put, del, toast, askConfirm } from '../api'

const props = defineProps({ kb: { type: Object, required: true }, kbId: { type: [String, Number], required: true } })
const emit = defineEmits(['close', 'changed'])

const tab = ref('kb')
const access = ref(null)
const canManage = computed(() => !!access.value?.can_manage_acl)
const isAdmin = computed(() => !!authState.user?.is_admin)

const LEVELS = [
  { key: 'none', label: '不可见' },
  { key: 'snippet', label: '仅检索片段' },
  { key: 'read', label: '只读、禁改' },
  { key: 'edit', label: '可编辑/上传' },
  { key: 'manage', label: '全权管理' },
]
const RANK = { none: 0, snippet: 1, read: 2, edit: 3, manage: 4 }
const ROLE_LABEL = { owner: '所有者', admin: '管理', editor: '编辑', contributor: '贡献者', viewer: '只读', guest: '访客' }
const ABILITIES = [
  { key: 'can_search', label: '检索与问答', desc: '命中结果可召回（snippet 档只返回截断片段）' },
  { key: 'can_read', label: '查看列表与全文接口', desc: '包括 /source、/text、/chunks' },
  { key: 'can_download', label: '下载原文', desc: '包括 /download、/file 与批量打包' },
  { key: 'can_edit', label: '上传、编辑与重建', desc: '修改文档内容与向量索引' },
  { key: 'can_manage_acl', label: '管理权限与库设置', desc: '配置成员 ACL、下载开关与文档例外' },
]
function roleLabel(r) { return ROLE_LABEL[r] || r || '—' }

const savingDefaults = ref(false)
const defaultForm = reactive({ visibility: 'team', default_access: 'read', default_allow_download: false })
const memberSource = ref('team')
const matrix = ref([])
const savingAcl = ref(false)
const teamMembers = ref([])
const allUsers = ref([])
const candidateUsers = computed(() => memberSource.value === 'all' && isAdmin.value ? allUsers.value : teamMembers.value)

const docs = ref([])
const docAcl = ref([])
const docKeyword = ref('')
const savingDoc = ref(false)
const grant = reactive({ userId: null, level: 'read', download: 'inherit', docIds: [] })

const filteredDocs = computed(() => {
  const kw = docKeyword.value.trim().toLowerCase()
  if (!kw) return docs.value
  return docs.value.filter(d => (d.filename || '').toLowerCase().includes(kw))
})

async function loadAccess() {
  access.value = await get(`/api/kbs/${props.kbId}/effective-access`).catch(() => null)
  if (canManage.value) {
    defaultForm.visibility = props.kb?.visibility || 'team'
    defaultForm.default_access = props.kb?.default_access || 'read'
    defaultForm.default_allow_download = !!props.kb?.default_allow_download
    await Promise.all([loadMembers(), loadKbAcl(), loadDocs(), loadDocAcl()])
    rebuildMatrix()
  }
}
onMounted(loadAccess)
watch(() => props.kbId, loadAccess)

async function loadMembers() {
  if (!props.kb?.team_id) { teamMembers.value = []; return }
  teamMembers.value = await get(`/api/teams/${props.kb.team_id}/members`).then(r => r.items || []).catch(() => [])
  allUsers.value = isAdmin.value ? await get('/api/admin/users').catch(() => []) : []
}
async function loadKbAcl() {
  const r = await get(`/api/kbs/${props.kbId}/acl`).catch(() => ({ items: [] }))
  return r.items || []
}
async function loadDocs() {
  docs.value = await get(`/api/kbs/${props.kbId}/document-list`).catch(() => [])
}
async function loadDocAcl() {
  const r = await get(`/api/kbs/${props.kbId}/doc-acl`).catch(() => ({ items: [] }))
  docAcl.value = r.items || []
}

let aclRows = []
function rebuildMatrix() {
  const users = memberSource.value === 'all' && isAdmin.value ? allUsers.value : teamMembers.value
  aclRows = users.map(u => ({
    user_id: u.user_id ?? u.id,
    username: u.username,
    role: u.role || '',
    level: 'inherit',
    download: 'inherit',
  }))
  loadKbAcl().then(items => {
    for (const it of items) {
      const row = aclRows.find(r => r.user_id === it.user_id)
      if (row) {
        row.level = it.access_level
        row.download = it.allow_download === null || it.allow_download === undefined
          ? 'inherit' : (it.allow_download ? '1' : '0')
      }
    }
    matrix.value = aclRows
  })
}

async function saveDefaults() {
  savingDefaults.value = true
  try {
    await put(`/api/kbs/${props.kbId}`, { ...defaultForm })
    await loadAccess()
    emit('changed')
    toast('默认规则已保存并立即生效', 'success')
  } catch {}
  finally { savingDefaults.value = false }
}
async function saveKbAcl() {
  savingAcl.value = true
  try {
    const items = matrix.value
      .filter(r => r.level !== 'inherit' || r.download !== 'inherit')
      .map(r => ({
        user_id: r.user_id,
        access_level: r.level === 'inherit' ? 'read' : r.level,
        allow_download: r.download === 'inherit' ? null : r.download === '1',
      }))
    await put(`/api/kbs/${props.kbId}/acl`, { items })
    await rebuildMatrix()
    emit('changed')
    toast('成员 ACL 已保存', 'success')
  } catch {}
  finally { savingAcl.value = false }
}
async function revokeKbAcl(row) {
  if (!await askConfirm(`撤销 ${row.username} 的库级例外，恢复继承默认规则？`, '撤销例外', '确认撤销', false)) return
  try {
    await del(`/api/kbs/${props.kbId}/acl/${row.user_id}`)
    row.level = 'inherit'; row.download = 'inherit'
    emit('changed')
    toast('已恢复继承默认', 'success')
  } catch {}
}

function toggleDoc(id) {
  const next = new Set(grant.docIds)
  next.has(id) ? next.delete(id) : next.add(id)
  grant.docIds = [...next]
}
function selectFilteredDocs() {
  const next = new Set(grant.docIds)
  filteredDocs.value.forEach(d => next.add(d.id))
  grant.docIds = [...next]
}
async function applyDocAcl() {
  if (!grant.userId || !grant.docIds.length) return
  const dl = grant.download === 'inherit' ? null : grant.download === '1'
  savingDoc.value = true
  try {
    if (grant.docIds.length === 1) {
      await put(`/api/documents/${grant.docIds[0]}/acl`, {
        user_id: grant.userId, access_level: grant.level, allow_download: dl,
      })
    } else {
      await post('/api/documents/batch-acl', {
        doc_ids: grant.docIds, user_id: grant.userId,
        access_level: grant.level, allow_download: dl,
      })
    }
    const n = grant.docIds.length
    grant.docIds = []
    await loadDocAcl()
    emit('changed')
    toast(`已为成员 #${grant.userId} 设置 ${n} 篇文档权限`, 'success')
  } catch {}
  finally { savingDoc.value = false }
}
async function revokeDocAcl(a) {
  if (!await askConfirm(`撤销「${a.filename}」对 ${a.username} 的文档级例外？`, '撤销文档例外', '确认撤销', false)) return
  try {
    await del(`/api/documents/${a.doc_id}/acl/${a.user_id}`)
    await loadDocAcl()
    emit('changed')
    toast('已撤销文档级例外', 'success')
  } catch {}
}
</script>

<style scoped>
.perm-mask { position: fixed; inset: 0; background: rgba(18,22,40,.52); backdrop-filter: blur(3px); z-index: 12000; display: flex; align-items: center; justify-content: center; padding: 20px; }
.perm-modal { width: min(980px, 96vw); max-height: 88vh; display: flex; flex-direction: column; background: var(--bg); border-radius: 16px; box-shadow: 0 24px 70px rgba(10,15,35,.4); overflow: hidden; }
.perm-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; padding: 18px 24px 12px; background: #fff; border-bottom: 1px solid var(--line); }
.perm-head h3 { font-size: 17px; }
.perm-tabs { display: flex; gap: 4px; padding: 0 20px; background: #fff; border-bottom: 1px solid var(--line); }
.ptab { border: none; border-bottom: 2px solid transparent; border-radius: 0; background: transparent; padding: 10px 14px; color: var(--text-2); font-weight: 600; font-size: 13px; }
.ptab:hover:not(:disabled) { background: transparent; transform: none; color: var(--text); }
.ptab.active { color: var(--primary); border-bottom-color: var(--primary); }
.perm-body { padding: 18px 24px 24px; overflow: auto; flex: 1; }
.perm-block { background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 18px; margin-bottom: 16px; }
.perm-block h4 { font-size: 14.5px; margin-bottom: 12px; }
.block-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 12px; }
.block-head h4 { margin: 0; }
.default-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; align-items: end; }
.save-field { display: flex; justify-content: flex-end; }
.field label { display: block; margin-bottom: 5px; font-size: 12.5px; }
.mini-select { width: auto; min-width: 110px; padding: 5px 26px 5px 9px; font-size: 12.5px; }
.grant-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; margin-bottom: 14px; }
.doc-picker { border: 1px solid var(--line); border-radius: 10px; padding: 12px; background: var(--line-soft); }
.doc-search { max-width: 260px; padding: 6px 10px; font-size: 12.5px; }
.doc-list { max-height: 190px; overflow: auto; display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 6px; }
.doc-item { display: flex; align-items: center; gap: 8px; padding: 6px 9px; background: #fff; border: 1px solid var(--line); border-radius: 7px; cursor: pointer; font-size: 12.5px; overflow: hidden; }
.doc-item span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.doc-item input { width: 14px; height: 14px; margin: 0; flex-shrink: 0; }
.notice { font-size: 13px; color: var(--text-2); background: var(--warn-soft); border: 1px solid #fde3a7; border-radius: 8px; padding: 10px 12px; }
.mine-row { display: flex; align-items: center; gap: 12px; margin-bottom: 14px; }
.tag.big { font-size: 14px; padding: 5px 14px; }
.ability-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 10px; }
.ability { display: flex; gap: 10px; align-items: flex-start; padding: 10px 12px; border: 1px solid var(--line); border-radius: 9px; opacity: .6; }
.ability.on { opacity: 1; background: var(--ok-soft); border-color: #c6ecd7; }
.ability > span { font-size: 15px; }
.ability b { font-size: 13px; }
</style>
