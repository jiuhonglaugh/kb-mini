<template>
  <div class="unc">
    <div class="card">
      <div class="section-title">
        <h3>👥 用户列表</h3>
        <div class="row" style="gap:8px">
          <span class="tag">{{ users.length }} 人</span>
          <button class="primary" @click="openCreate">＋ 新建用户</button>
        </div>
      </div>
      <p class="hint cap-intro">
        <template v-if="isRealAdmin">权限由系统管理员统一配置（平台级、全局生效）；团队内角色和文档权限在「团队与权限」里配置。</template>
        <template v-else>你看到的是自己创建的子用户，只能做基础账号管理（禁用/重置密码/删除）；配置权限仅系统管理员可操作。</template>
      </p>
      <div class="table-scroll" v-if="users.length">
        <table class="users-table">
          <thead><tr><th>用户</th><th>创建者</th><th>权限</th><th>状态</th><th>最后登录</th><th style="text-align:right">操作</th></tr></thead>
          <tbody>
            <tr v-for="u in users" :key="u.id" :class="{ 'row-disabled': u.disabled }">
              <td>
                <b>{{ u.username }}</b><span class="muted uid">#{{ u.id }}</span>
                <span v-if="u.is_super_admin" class="tag amber tight">超级管理员</span>
                <span v-else-if="u.is_admin" class="tag tight">管理员</span>
              </td>
              <td class="muted nowrap">{{ creatorLabel(u) }}</td>
              <td>
                <div class="cap-chips" v-if="capSummary(u).length">
                  <span v-for="c in capSummary(u)" :key="c" class="tag cap-chip">{{ capLabel(c) }}</span>
                </div>
                <span v-else class="muted">{{ u.is_admin ? '全部（管理员）' : '基础功能' }}</span>
              </td>
              <td><span class="tag" :class="u.disabled ? 'red' : 'green'">{{ u.disabled ? '已禁用' : '正常' }}</span></td>
              <td class="muted nowrap">{{ u.last_login_at || '从未登录' }}</td>
              <td>
                <div class="row ops">
                  <button v-if="isRealAdmin && !u.is_admin" class="sm" @click="openCaps(u)">权限</button>
                  <button class="sm" :disabled="u.is_admin && !isRealAdmin" @click="toggleDisabled(u)">{{ u.disabled ? '启用' : '禁用' }}</button>
                  <button class="sm" :disabled="u.is_admin && !isRealAdmin" @click="openReset(u)">重置密码</button>
                  <button class="sm danger" :disabled="u.is_admin && !isRealAdmin" @click="remove(u)">删除</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="empty" style="padding:20px">暂无用户</div>
    </div>

    <!-- 新建用户 -->
    <div v-if="createModal" class="modal-mask" @click.self="closeCreate">
      <div class="modal narrow">
        <div class="modal-head"><h3>新建用户</h3><button class="ghost" @click="closeCreate">✕</button></div>
        <div class="form-grid">
          <div class="field"><label>用户名</label><input v-model="username" placeholder="登录名" @keyup.enter="create" /></div>
          <div class="field"><label>密码（至少 6 位）</label><input v-model="createPwd" type="password" placeholder="密码" /></div>
          <div class="field"><label>确认密码</label><input v-model="createPwd2" type="password" placeholder="再次输入" @keyup.enter="create" /></div>
        </div>
        <div v-if="createPwd2 && createPwd !== createPwd2" class="err-line">两次输入的密码不一致</div>
        <template v-if="isRealAdmin">
          <label class="toggle"><input v-model="isAdmin" type="checkbox" /> 设为管理员（拥有全部权限与授权权，慎用）</label>
          <div v-if="!isAdmin" class="cap-block">
            <div class="cap-block-head"><span>权限</span><span class="muted">默认全不选，按需勾选</span></div>
            <div class="cap-grid">
              <label v-for="c in capabilities" :key="c.key" class="cap-item" :class="{ on: hasNewCap(c.key) }">
                <input type="checkbox" :checked="hasNewCap(c.key)" @change="toggleNewCap(c.key)" />
                <span class="cap-text"><b>{{ c.label }}</b><i>{{ c.hint }}</i></span>
              </label>
            </div>
          </div>
        </template>
        <div v-else class="cap-scope-note">非管理员创建的用户仅具备基础功能，权限由系统管理员配置。</div>
        <div class="modal-actions">
          <button class="secondary" @click="closeCreate">取消</button>
          <button class="primary" @click="create" :disabled="!canCreate">创建</button>
        </div>
      </div>
    </div>

    <!-- 配置权限（仅管理员） -->
    <div v-if="capTarget" class="modal-mask" @click.self="capTarget = null">
      <div class="modal narrow">
        <div class="modal-head"><h3>配置权限 · {{ capTarget.username }}</h3><button class="ghost" @click="capTarget = null">✕</button></div>
        <div class="cap-grid">
          <label v-for="c in capabilities" :key="c.key" class="cap-item" :class="{ on: hasEditCap(c.key) }">
            <input type="checkbox" :checked="hasEditCap(c.key)" @change="toggleEditCap(c.key)" />
            <span class="cap-text"><b>{{ c.label }}</b><i>{{ c.hint }}</i></span>
          </label>
        </div>
        <div class="cap-scope-note">权限为平台级、全局生效，保存后立即生效并写入审计；不勾选则为仅基础功能。</div>
        <div class="modal-actions">
          <button class="secondary" @click="capTarget = null">取消</button>
          <button class="primary" @click="saveCaps" :disabled="savingCaps">{{ savingCaps ? '保存中…' : '保存' }}</button>
        </div>
      </div>
    </div>

    <!-- 重置密码 -->
    <div v-if="resetTarget" class="modal-mask" @click.self="resetTarget = null">
      <div class="modal narrow">
        <div class="modal-head"><h3>重置密码 · {{ resetTarget.username }}</h3><button class="ghost" @click="resetTarget = null">✕</button></div>
        <div class="form-grid">
          <div class="field"><label>新密码（至少 6 位）</label><input v-model="resetPwd" type="password" placeholder="新密码" /></div>
          <div class="field"><label>确认新密码</label><input v-model="resetPwd2" type="password" placeholder="再次输入" @keyup.enter="doReset" /></div>
        </div>
        <div v-if="resetPwd2 && resetPwd !== resetPwd2" class="err-line">两次输入的密码不一致</div>
        <div class="modal-actions">
          <button class="secondary" @click="resetTarget = null">取消</button>
          <button class="primary" @click="doReset" :disabled="!canReset">确认重置</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onActivated } from 'vue'
import { get, post, del, put, toast, askConfirm } from '../api'
import { authState } from '../store'

const FALLBACK_CAPS = [
  { key: 'team.create', label: '创建团队' },
  { key: 'user.manage', label: '用户管理' },
  { key: 'audit.view', label: '查看审计日志' },
]
const CAP_HINTS = {
  'team.create': '可新建团队并成为 owner',
  'user.manage': '可管理自己创建的子用户',
  'audit.view': '可查看本人及子用户的审计日志',
}

const isRealAdmin = computed(() => !!authState.user?.is_admin)
const users = ref([])
const capabilities = ref([])

const createModal = ref(false)
const username = ref('')
const createPwd = ref('')
const createPwd2 = ref('')
const isAdmin = ref(false)
const newCaps = ref([])
const canCreate = computed(() =>
  !!username.value.trim() && createPwd.value.length >= 6 && createPwd.value === createPwd2.value
)

const capTarget = ref(null)
const editCaps = ref([])
const savingCaps = ref(false)

const resetTarget = ref(null)
const resetPwd = ref('')
const resetPwd2 = ref('')
const canReset = computed(() => resetPwd.value.length >= 6 && resetPwd.value === resetPwd2.value)

function capLabel(key) {
  return capabilities.value.find(c => c.key === key)?.label || FALLBACK_CAPS.find(c => c.key === key)?.label || key
}
function capSummary(u) {
  if (u.is_admin) return []
  return u.capabilities || []
}
function creatorLabel(u) {
  if (u.created_by_name) return u.created_by_name
  if (u.created_by) return `#${u.created_by}`
  return '系统'
}

async function load() {
  try {
    const [us, cs] = await Promise.all([
      get('/api/admin/users'),
      get('/api/capabilities').then(r => r.items || []).catch(() => []),
    ])
    users.value = us || []
    const list = (cs.length ? cs : FALLBACK_CAPS).map(c => ({ ...c, hint: CAP_HINTS[c.key] || '' }))
    capabilities.value = list
  } catch {}
}
onMounted(load)
onActivated(load)

function openCreate() {
  username.value = ''; createPwd.value = ''; createPwd2.value = ''
  isAdmin.value = false; newCaps.value = []
  createModal.value = true
}
function closeCreate() { createModal.value = false }
function hasNewCap(key) { return newCaps.value.includes(key) }
function toggleNewCap(key) {
  newCaps.value = hasNewCap(key) ? newCaps.value.filter(k => k !== key) : [...newCaps.value, key]
}
async function create() {
  if (!canCreate.value) return
  try {
    const canAssign = isRealAdmin.value && !isAdmin.value
    await post('/api/admin/users', {
      username: username.value.trim(),
      password: createPwd.value,
      is_admin: isRealAdmin.value && isAdmin.value,
      capabilities: canAssign
        ? newCaps.value.map(c => ({ capability: c, scope_type: 'global', scope_id: 0 }))
        : [],
    })
    closeCreate()
    await load()
    toast('用户已创建', 'success')
  } catch {}
}

async function openCaps(u) {
  if (!isRealAdmin.value) {
    toast('仅系统管理员可配置权限', 'error')
    return
  }
  capTarget.value = u
  const r = await get(`/api/users/${u.id}/capabilities`).catch(() => ({ items: [] }))
  editCaps.value = (r.items || []).map(it => it.capability)
}
function hasEditCap(key) { return editCaps.value.includes(key) }
function toggleEditCap(key) {
  editCaps.value = hasEditCap(key) ? editCaps.value.filter(k => k !== key) : [...editCaps.value, key]
}
async function saveCaps() {
  if (!capTarget.value) return
  savingCaps.value = true
  try {
    await put(`/api/users/${capTarget.value.id}/capabilities`, {
      capabilities: editCaps.value.map(c => ({ capability: c, scope_type: 'global', scope_id: 0 })),
    })
    capTarget.value = null
    await load()
    toast('权限已更新', 'success')
  } catch {}
  finally { savingCaps.value = false }
}

async function toggleDisabled(u) {
  const act = u.disabled ? '启用' : '禁用'
  const msg = u.disabled
    ? `启用用户「${u.username}」？启用后该用户可正常登录。`
    : `禁用用户「${u.username}」？禁用后该用户将无法登录，已有的会话也会失效。`
  if (!await askConfirm(msg, `${act}用户`, `确认${act}`, !u.disabled)) return
  try {
    await put(`/api/admin/users/${u.id}/disabled`, { disabled: !u.disabled })
    await load()
    toast(`已${act}`, 'success')
  } catch {}
}

async function remove(u) {
  if (!await askConfirm(`删除用户「${u.username}」？该用户的个人知识库、文档与上传文件会一并删除，不可恢复；团队知识库会保留。若该用户仍是团队创建者或团队知识库授权人，删除会被拒绝，需先在「团队与权限」里转交或解散后再删。`, '删除用户')) return
  try {
    await del(`/api/admin/users/${u.id}`)
    await load()
    toast('用户已删除', 'success')
  } catch {}
}

function openReset(u) { resetTarget.value = u; resetPwd.value = ''; resetPwd2.value = '' }
async function doReset() {
  if (!canReset.value) {
    if (resetPwd.value !== resetPwd2.value) toast('两次输入的密码不一致', 'error')
    return
  }
  try {
    await put(`/api/admin/users/${resetTarget.value.id}/password`, { password: resetPwd.value })
    resetTarget.value = null
    resetPwd.value = ''; resetPwd2.value = ''
    toast('密码已重置', 'success')
  } catch {}
}
</script>

<style scoped>
.unc { width: 100%; }
.unc .card { padding: 18px 20px; margin-bottom: 14px; }
.section-title { margin-bottom: 10px; }
.section-title h3 { font-size: 15px; }
.cap-intro { margin: 0 0 12px; line-height: 1.6; }
.users-table td { padding: 10px 8px; font-size: 13px; }
.users-table th { padding: 9px 8px; }
.users-table th:last-child, .users-table td:last-child { position: sticky; right: 0; background: #fff; }
.users-table tbody tr:hover td:last-child { background: #fafbff; }
.uid { font-size: 12px; margin-left: 6px; }
.tag.tight { margin-left: 6px; font-size: 11px; padding: 1px 7px; }
.nowrap { white-space: nowrap; font-size: 12.5px; }
.cap-chips { display: flex; flex-wrap: wrap; gap: 4px; }
.cap-chip { font-size: 11px; padding: 1px 8px; }
.ops { justify-content: flex-end; gap: 5px; flex-wrap: nowrap; }
button.sm { padding: 4px 10px; font-size: 12.5px; border-radius: 7px; }
.row-disabled { opacity: .58; }
.modal.narrow { max-width: 460px; padding: 20px 22px; border-radius: 14px; }
.modal-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.modal-head h3 { font-size: 15px; }
.modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
.modal.narrow input, .modal.narrow select, .modal.narrow textarea { padding: 8px 10px; font-size: 13px; }
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.form-grid .field:first-child { grid-column: 1 / -1; }
.field { margin-bottom: 0; }
.field label { display: block; margin-bottom: 4px; font-size: 12.5px; }
.toggle { display: flex; align-items: center; gap: 7px; cursor: pointer; margin-top: 12px; font-size: 13px; }
.toggle input { width: 15px; height: 15px; margin: 0; accent-color: var(--primary); }
.err-line { color: var(--danger); font-size: 12px; margin-top: 6px; }
.cap-block { margin-top: 12px; padding: 10px 12px; background: var(--line-soft); border-radius: 10px; }
.cap-block-head { display: flex; justify-content: space-between; align-items: baseline; font-size: 12.5px; font-weight: 600; margin-bottom: 8px; }
.cap-block-head .muted { font-weight: 400; font-size: 12px; }
.cap-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.cap-item { display: flex; align-items: flex-start; gap: 7px; padding: 7px 9px; border: 1px solid var(--line); border-radius: 8px; background: #fff; cursor: pointer; }
.cap-item.on { border-color: var(--primary-2); background: var(--primary-soft); }
.cap-item input { width: 14px; height: 14px; margin: 1px 0 0; accent-color: var(--primary); flex-shrink: 0; }
.cap-text { display: flex; flex-direction: column; line-height: 1.35; min-width: 0; }
.cap-text b { font-size: 12.5px; font-weight: 600; color: var(--text); }
.cap-text i { font-style: normal; font-size: 11px; color: var(--muted); }
.cap-scope-note { margin-top: 10px; font-size: 12px; color: var(--muted); }
@media (max-width: 640px) {
  .cap-grid, .form-grid { grid-template-columns: 1fr; }
}
</style>
