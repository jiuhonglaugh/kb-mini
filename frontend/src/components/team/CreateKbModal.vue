<template>
  <div v-if="modelValue" class="modal-mask" @click.self="close">
    <div class="modal narrow">
      <div class="modal-head"><h3>新建团队知识库 · {{ currentTeam?.name }}</h3><button class="ghost" @click="close">✕</button></div>
      <div class="field"><label>名称 <span class="req">*</span></label><input v-model="kbForm.name" placeholder="例如：技术规范" /></div>
      <div class="field"><label>描述</label><textarea v-model="kbForm.description" rows="2"></textarea></div>
      <div class="field">
        <label>团队向量化接口</label>
        <select v-model="kbForm.embed_profile_id">
          <option v-if="!embedProfiles.length" :value="null" disabled>团队暂无接口（创建时自动生成团队默认接口）</option>
          <option v-for="p in embedProfiles" :key="p.id" :value="p.id">{{ p.name }} · {{ p.model || '自动探测' }}{{ p.is_default ? '（默认）' : '' }}</option>
        </select>
        <div class="hint">团队知识库只能绑定本团队的向量化接口；接口可在「团队管理」页签的「团队模型接口」中维护。</div>
      </div>
      <div class="field">
        <label>团队重排序接口（按库绑定）</label>
        <select v-model="kbForm.rerank_profile_id">
          <option :value="null">跟随默认（团队默认 → 个人默认）</option>
          <option v-for="p in rerankProfiles" :key="p.id" :value="p.id">
            {{ p.name }} · {{ p.model || '自动探测' }}{{ p.is_default ? '（默认）' : '' }}
          </option>
        </select>
        <div class="hint">只列出本团队重排接口；选定后本库优先采用，创建后也可在知识库设置中调整。</div>
      </div>
      <div class="form-grid">
        <div class="field">
          <label>候选池倍率（覆盖全局）</label>
          <input v-model.number="kbForm.rerank_candidate_multiplier" type="number" min="0" max="10" placeholder="留空用全局默认" />
        </div>
        <div class="field">
          <label>精排过滤线（覆盖全局）</label>
          <input v-model.number="kbForm.rerank_min_score" type="number" step="0.05" min="-1" max="1" placeholder="留空用全局默认" />
        </div>
      </div>
      <div class="form-grid">
        <div class="field">
          <label>成员默认档位</label>
          <select v-model="kbForm.default_access">
            <option value="read">read · 可看不可改</option>
            <option value="snippet">snippet · 仅问答片段</option>
            <option value="edit">edit · 可编辑</option>
            <option value="none">none · 仅点名授权</option>
          </select>
        </div>
        <div class="field">
          <label>成员默认下载</label>
          <select v-model="kbForm.default_allow_download">
            <option :value="false">禁止（推荐）</option>
            <option :value="true">允许</option>
          </select>
        </div>
      </div>
      <p class="hint">创建后你是该库授权人，可在「文档权限」页签中指定成员与文档权限。</p>
      <div class="modal-actions">
        <button class="secondary" @click="close">取消</button>
        <button class="primary" @click="submit" :disabled="!kbForm.name.trim() || (embedProfiles.length > 0 && !kbForm.embed_profile_id)">创建</button>
      </div>
    </div>
  </div>
</template>

<script setup>
// 新建团队知识库弹窗：打开时拉取本团队的向量化 / 重排接口列表，默认档位跟团队设置
import { ref, watch } from 'vue'
import { get } from '../../api'
import { useTeam } from './context'

const props = defineProps({ modelValue: { type: Boolean, default: false } })
const emit = defineEmits(['update:modelValue'])
const ctx = useTeam()
const { currentTeam } = ctx
const kbForm = ref(emptyForm())
const embedProfiles = ref([])
const rerankProfiles = ref([])

function emptyForm() {
  return {
    name: '', description: '', embed_profile_id: null, rerank_profile_id: null,
    rerank_candidate_multiplier: null, rerank_min_score: null,
    default_access: 'read', default_allow_download: false,
  }
}
watch(() => props.modelValue, async (open) => {
  if (!open) return
  kbForm.value = { ...emptyForm(), default_access: currentTeam.value?.default_kb_access || 'read' }
  const [ep, rp] = await Promise.all([
    get(`/api/teams/${currentTeam.value.id}/profiles/embedding`).catch(() => []),
    get(`/api/teams/${currentTeam.value.id}/profiles/rerank`).catch(() => []),
  ])
  embedProfiles.value = ep || []
  rerankProfiles.value = rp || []
  kbForm.value.embed_profile_id = embedProfiles.value.find(p => p.is_default)?.id || embedProfiles.value[0]?.id || null
})

function close() { emit('update:modelValue', false) }
async function submit() {
  if (!kbForm.value.name.trim()) return
  if (await ctx.createTeamKb(kbForm.value)) close()
}
</script>

<style scoped>
.modal.narrow { max-width: 450px; padding: 20px 22px; border-radius: 14px; }
.modal-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.modal-head h3 { font-size: 15px; }
.modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
.modal.narrow input, .modal.narrow select, .modal.narrow textarea { padding: 8px 10px; font-size: 13px; }
.field { margin-bottom: 10px; }
.field label { display: block; margin-bottom: 4px; font-size: 12.5px; }
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.req { color: var(--danger); }

@media (max-width: 900px) {
  .form-grid { grid-template-columns: 1fr; }
}
</style>
