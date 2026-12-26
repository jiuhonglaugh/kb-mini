<template>
  <div v-if="modelValue" class="modal-mask" @click.self="close">
    <div class="modal narrow">
      <div class="modal-head">
        <h3>{{ isCreate ? '新建团队' : `团队设置 · ${currentTeam?.name}` }}</h3>
        <button class="ghost" @click="close">✕</button>
      </div>
      <div class="field">
        <label>团队名称 <span v-if="isCreate" class="req">*</span></label>
        <input v-model="form.name" :placeholder="isCreate ? '例如：研发中心' : ''" />
      </div>
      <div class="field">
        <label>描述</label>
        <textarea v-model="form.description" rows="2" :placeholder="isCreate ? '团队用途（可选）' : ''"></textarea>
      </div>
      <div class="field">
        <label>{{ isCreate ? '团队新库默认访问档位' : '新库默认访问档位' }}</label>
        <select v-model="form.default_kb_access">
          <option value="read">read · 成员可查看、不可改</option>
          <option value="snippet">snippet · 仅问答片段</option>
          <option value="edit">edit · 成员可编辑</option>
          <option value="none">none · 仅点名授权</option>
        </select>
      </div>
      <p class="hint">{{ isCreate ? '创建后你自动成为团队 owner，可拉人、建团队库、转入个人库。' : '只影响之后新建或转入的库，不改动已有库。' }}</p>
      <div class="modal-actions">
        <button class="secondary" @click="close">取消</button>
        <button class="primary" @click="submit" :disabled="isCreate && !form.name.trim()">{{ isCreate ? '创建' : '保存' }}</button>
      </div>
    </div>
  </div>
</template>

<script setup>
// 新建 / 编辑团队弹窗：mode='create' 走 POST 建团队，mode='edit' 走 PUT 保存当前团队设置
import { ref, computed, watch } from 'vue'
import { useTeam } from './context'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  mode: { type: String, default: 'create' },
})
const emit = defineEmits(['update:modelValue'])
const ctx = useTeam()
const { currentTeam } = ctx
const isCreate = computed(() => props.mode === 'create')
const form = ref({ name: '', description: '', default_kb_access: 'read' })

function fill() {
  if (isCreate.value) {
    form.value = { name: '', description: '', default_kb_access: 'read' }
    return
  }
  const t = currentTeam.value
  if (t) form.value = { name: t.name, description: t.description || '', default_kb_access: t.default_kb_access || 'read' }
}
watch(() => props.modelValue, (open) => { if (open) fill() })

function close() { emit('update:modelValue', false) }
async function submit() {
  if (isCreate.value) {
    if (!form.value.name.trim()) return
    if (await ctx.createTeam(form.value)) close()
  } else if (await ctx.saveTeam(form.value)) {
    close()
  }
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
.req { color: var(--danger); }
</style>
