<template>
  <div v-if="modelValue" class="modal-mask" @click.self="close">
    <div class="modal narrow">
      <div class="modal-head"><h3>个人库转入 · {{ currentTeam?.name }}</h3><button class="ghost" @click="close">✕</button></div>
      <p class="hint" style="margin-top:0">只变更归属，文档与切块原样保留；转入后默认档位 <b>{{ levelLabel(currentTeam?.default_kb_access) }}</b>、禁止下载，你仍是该库授权人。团队内不得重名。</p>
      <div v-if="personalKbs.length" class="pick-list">
        <label v-for="kb in personalKbs" :key="kb.id" class="pick-item">
          <input type="radio" :value="kb.id" v-model="importKbId" />
          <span><b>{{ kb.name }}</b> <span class="muted">· {{ kb.doc_count }} 文档</span></span>
        </label>
      </div>
      <div v-else class="empty small">你名下没有可转入的个人知识库</div>
      <div class="modal-actions">
        <button class="secondary" @click="close">取消</button>
        <button class="primary" @click="submit" :disabled="!importKbId">确认转入</button>
      </div>
    </div>
  </div>
</template>

<script setup>
// 个人库转入团队弹窗：打开时拉取当前用户名下的个人知识库
import { ref, watch } from 'vue'
import { useTeam } from './context'
import { levelLabel } from './shared'

const props = defineProps({ modelValue: { type: Boolean, default: false } })
const emit = defineEmits(['update:modelValue'])
const ctx = useTeam()
const { currentTeam, personalKbs } = ctx
const importKbId = ref(null)
watch(() => props.modelValue, (open) => {
  if (!open) return
  importKbId.value = null
  ctx.loadPersonalKbs()
})

function close() { emit('update:modelValue', false) }
async function submit() {
  if (!importKbId.value) return
  if (await ctx.importKb(importKbId.value)) close()
}
</script>

<style scoped>
.modal.narrow { max-width: 450px; padding: 20px 22px; border-radius: 14px; }
.modal-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.modal-head h3 { font-size: 15px; }
.modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
.empty.small { padding: 14px 6px; font-size: 12.5px; color: var(--text-2); text-align: center; }
.pick-list { display: flex; flex-direction: column; gap: 6px; margin: 10px 0; max-height: 220px; overflow: auto; }
.pick-item { display: flex; align-items: center; gap: 9px; padding: 8px 10px; border: 1px solid var(--line); border-radius: 8px; cursor: pointer; font-size: 13px; }
.pick-item input { width: 14px; height: 14px; margin: 0; }
</style>
