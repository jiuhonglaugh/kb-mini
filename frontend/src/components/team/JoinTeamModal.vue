<template>
  <div v-if="modelValue" class="modal-mask" @click.self="close">
    <div class="modal narrow">
      <div class="modal-head"><h3>凭邀请码加入团队</h3><button class="ghost" @click="close">✕</button></div>
      <div class="field"><label>邀请码</label><input v-model="code" placeholder="输入团队邀请码" @keyup.enter="submit" /></div>
      <p class="hint">加入后为只读角色，需要更高权限请联系团队管理员调整。</p>
      <div class="modal-actions">
        <button class="secondary" @click="close">取消</button>
        <button class="primary" @click="submit" :disabled="!code.trim()">加入</button>
      </div>
    </div>
  </div>
</template>

<script setup>
// 凭邀请码加入团队弹窗
import { ref, watch } from 'vue'
import { useTeam } from './context'

const props = defineProps({ modelValue: { type: Boolean, default: false } })
const emit = defineEmits(['update:modelValue'])
const ctx = useTeam()
const code = ref('')
watch(() => props.modelValue, (open) => { if (open) code.value = '' })

function close() { emit('update:modelValue', false) }
async function submit() {
  if (!code.value.trim()) return
  if (await ctx.joinTeam(code.value)) close()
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
