<template>
  <div v-if="kb" class="modal-mask" @click.self="close">
    <div class="modal narrow">
      <div class="modal-head"><h3>接管/转让库所有权</h3><button class="ghost" @click="close">✕</button></div>
      <p class="hint" style="margin-top:0">创建者离岗时的兜底：只转移授权权（owner_id），不搬移数据，记入审计。</p>
      <div class="field"><label>知识库</label><input :value="kb.name" disabled /></div>
      <div class="field">
        <label>新授权人</label>
        <select v-model="to">
          <option v-for="u in allUsers" :key="u.id" :value="u.id">{{ u.username }}（#{{ u.id }}）</option>
        </select>
      </div>
      <div class="field"><label>原因</label><input v-model="reason" placeholder="例如：原创建者离职" /></div>
      <div class="modal-actions">
        <button class="secondary" @click="close">取消</button>
        <button class="primary" @click="submit" :disabled="!to">确认接管</button>
      </div>
    </div>
  </div>
</template>

<script setup>
// 接管/转让知识库所有权弹窗（仅系统管理员，从团队知识库行的「接管」打开）
import { ref, watch } from 'vue'
import { useTeam } from './context'

const props = defineProps({ kb: { type: Object, default: null } })
const emit = defineEmits(['close'])
const ctx = useTeam()
const { allUsers } = ctx
const to = ref(null)
const reason = ref('')
watch(() => props.kb, (kb) => {
  if (!kb) return
  to.value = kb.owner_id
  reason.value = ''
})

function close() { emit('close') }
async function submit() {
  if (!to.value || !props.kb) return
  if (await ctx.doTransfer(props.kb, to.value, reason.value)) close()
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
</style>
