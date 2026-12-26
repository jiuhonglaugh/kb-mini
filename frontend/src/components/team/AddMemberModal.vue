<template>
  <div v-if="modelValue" class="modal-mask" @click.self="close">
    <div class="modal narrow add-modal">
      <div class="modal-head"><h3>添加成员 · {{ currentTeam?.name }}</h3><button class="ghost" @click="close">✕</button></div>
      <div class="field">
        <label>选择用户（我创建的用户优先）</label>
        <input v-model="candKeyword" placeholder="搜索用户名…" />
      </div>
      <div class="cand-list">
        <label v-for="c in filteredCandidates" :key="c.id" class="cand-item" :class="{ on: selectedCandidates.includes(c.id) }">
          <input type="checkbox" :checked="selectedCandidates.includes(c.id)" @change="toggleCandidate(c.id)" />
          <span class="cand-name"><b>{{ c.username }}</b><span class="muted"> #{{ c.id }}</span></span>
          <span v-if="c.created_by_me" class="tag tiny mine-tag">我创建</span>
          <span v-else class="muted cand-creator">{{ c.created_by_name || '系统' }} 创建</span>
        </label>
        <div v-if="!filteredCandidates.length" class="empty small">没有可添加的用户</div>
      </div>
      <div class="field">
        <label>团队角色</label>
        <select v-model="memberForm.role">
          <option v-for="r in selectableRoles" :key="r.key" :value="r.key">{{ r.label }}（{{ r.key }}）</option>
        </select>
      </div>
      <div v-if="manageableKbs.length" class="grant-kb-box">
        <div class="cap-block-head"><span>入队后批量授权（可选）</span><span class="muted">不选则按库默认规则</span></div>
        <div class="form-grid">
          <div class="field">
            <label>知识库</label>
            <select v-model="memberForm.kbId">
              <option value="">不额外授权</option>
              <option v-for="kb in manageableKbs" :key="kb.id" :value="kb.id">{{ kb.name }}</option>
            </select>
          </div>
          <div class="field">
            <label>库级档位</label>
            <select v-model="memberForm.kbLevel" :disabled="!memberForm.kbId">
              <option v-for="l in PERM_LEVELS" :key="l.key" :value="l.key">{{ l.label }}</option>
            </select>
          </div>
        </div>
        <label class="toggle-inline"><input type="checkbox" v-model="memberForm.kbDownload" :disabled="!memberForm.kbId" /> 允许下载</label>
      </div>
      <p class="hint">已选 {{ selectedCandidates.length }} 人；加入后可继续在「文档权限」页签里按树形设置具体文档权限。</p>
      <div class="modal-actions">
        <button class="secondary" @click="close">取消</button>
        <button class="primary" @click="addMember" :disabled="!selectedCandidates.length || addingMembers">{{ addingMembers ? '添加中…' : `批量添加 (${selectedCandidates.length})` }}</button>
      </div>
    </div>
  </div>
</template>

<script setup>
// 批量添加成员弹窗：候选用户搜索 + 团队角色 + 可选入队后批量授权某个团队知识库
import { ref, computed, watch } from 'vue'
import { get, post, put, toast } from '../../api'
import { useTeam } from './context'
import { PERM_LEVELS } from './shared'

const props = defineProps({ modelValue: { type: Boolean, default: false } })
const emit = defineEmits(['update:modelValue'])
const ctx = useTeam()
const { currentTeam, selectedTeamId, manageableKbs, selectableRoles } = ctx

const memberForm = ref(emptyForm())
const candidates = ref([])
const candKeyword = ref('')
const selectedCandidates = ref([])
const addingMembers = ref(false)
const filteredCandidates = computed(() => {
  const kw = candKeyword.value.trim().toLowerCase()
  if (!kw) return candidates.value
  return candidates.value.filter(c => (c.username || '').toLowerCase().includes(kw))
})

function emptyForm() {
  return { role: 'viewer', kbId: '', kbLevel: 'read', kbDownload: false }
}
watch(() => props.modelValue, async (open) => {
  if (!open) return
  memberForm.value = emptyForm()
  candKeyword.value = ''
  selectedCandidates.value = []
  candidates.value = await get(`/api/teams/${selectedTeamId.value}/member-candidates`)
    .then(r => r.items || []).catch(() => [])
})

function close() { emit('update:modelValue', false) }
function toggleCandidate(id) {
  selectedCandidates.value = selectedCandidates.value.includes(id)
    ? selectedCandidates.value.filter(x => x !== id)
    : [...selectedCandidates.value, id]
}
async function grantKbBatch(userIds) {
  const kbId = Number(memberForm.value.kbId)
  if (!kbId || !userIds.length) return
  const existing = await get(`/api/kbs/${kbId}/acl`)
    .then(r => r.items || []).catch(() => [])
  const map = new Map(existing.map(it => [Number(it.user_id), {
    user_id: it.user_id,
    access_level: it.access_level,
    allow_download: it.allow_download === null || it.allow_download === undefined ? null : !!it.allow_download,
  }]))
  for (const uid of userIds) {
    map.set(Number(uid), {
      user_id: Number(uid),
      access_level: memberForm.value.kbLevel,
      allow_download: memberForm.value.kbDownload,
    })
  }
  await put(`/api/kbs/${kbId}/acl`, { items: [...map.values()] })
}
async function addMember() {
  if (!selectedCandidates.value.length) return
  addingMembers.value = true
  let added = 0
  try {
    const usernames = selectedCandidates.value
      .map(id => candidates.value.find(c => c.id === id)?.username)
      .filter(Boolean)
    for (const username of usernames) {
      try {
        await post(`/api/teams/${selectedTeamId.value}/members`, { username, role: memberForm.value.role })
        added += 1
      } catch {}
    }
    if (added && memberForm.value.kbId) {
      await grantKbBatch(selectedCandidates.value).catch(() => {})
    }
    close()
    await ctx.loadTeamDetail(selectedTeamId.value)
    toast(`已添加 ${added} 位成员` + (memberForm.value.kbId ? '并完成知识库授权' : ''), 'success')
  } finally { addingMembers.value = false }
}
</script>

<style scoped>
.modal.narrow { max-width: 450px; padding: 20px 22px; border-radius: 14px; }
.add-modal { max-width: 520px !important; }
.modal-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.modal-head h3 { font-size: 15px; }
.modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
.modal.narrow input, .modal.narrow select, .modal.narrow textarea { padding: 8px 10px; font-size: 13px; }
.field { margin-bottom: 10px; }
.field label { display: block; margin-bottom: 4px; font-size: 12.5px; }
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.empty.small { padding: 14px 6px; font-size: 12.5px; color: var(--text-2); text-align: center; }
.tag.tiny { font-size: 11px; padding: 1px 7px; margin-left: 6px; }

.cand-list { border: 1px solid var(--line); border-radius: 9px; padding: 5px; max-height: 190px; overflow: auto; margin-bottom: 10px; background: var(--line-soft); }
.cand-item { display: flex; align-items: center; gap: 7px; padding: 6px 8px; border-radius: 7px; cursor: pointer; font-size: 12.5px; background: #fff; margin-bottom: 4px; border: 1px solid transparent; }
.cand-item:last-child { margin-bottom: 0; }
.cand-item.on { border-color: var(--primary-2); background: var(--primary-soft); }
.cand-item input { width: 14px; height: 14px; margin: 0; accent-color: var(--primary); flex-shrink: 0; }
.cand-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cand-creator { font-size: 11px; white-space: nowrap; }
.mine-tag { margin-left: 0; background: var(--primary-soft); color: var(--primary); }
.grant-kb-box { margin-top: 10px; padding: 10px 12px; background: var(--line-soft); border-radius: 10px; }
.grant-kb-box .cap-block-head { display: flex; justify-content: space-between; align-items: baseline; font-size: 12.5px; font-weight: 600; margin-bottom: 8px; }
.grant-kb-box .cap-block-head .muted { font-weight: 400; font-size: 11px; }
.grant-kb-box .field { margin-bottom: 6px; }
.toggle-inline { display: flex; align-items: center; gap: 6px; font-size: 12px; cursor: pointer; }
.toggle-inline input { width: 14px; height: 14px; margin: 0; accent-color: var(--primary); }

@media (max-width: 900px) {
  .form-grid { grid-template-columns: 1fr; }
}
</style>
