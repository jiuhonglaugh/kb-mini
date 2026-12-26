<template>
  <!-- 失效期望文档重绑弹窗 -->
  <div v-if="rebindOpen" class="modal-mask" @click.self="rebindOpen = false">
    <div class="modal wide" style="max-width: 760px">
      <h3>重绑失效的期望文档</h3>
      <div class="hint" style="margin-bottom:10px">
        每条失效引用选一个目标文档；没有同名候选的可选其它文档或留空跳过，之后再在用例里手工编辑。
      </div>
      <div class="rebind-list">
        <div v-for="it in staleRefs.items" :key="it.case_id" class="rb-item">
          <div class="rb-head">
            <span class="tag" :title="it.dataset_name">{{ it.dataset_name }}</span>
            <span class="rb-query">{{ it.query }}</span>
          </div>
          <div v-for="ref in it.refs" :key="it.case_id + '-' + ref.doc_id" class="rb-ref">
            <span class="rb-old" title="已失效的期望文档">✕ {{ ref.name || ('文档 #' + ref.doc_id) }}（#{{ ref.doc_id }}）</span>
            <span class="rb-arrow">→</span>
            <select v-model.number="rebindChoice[rbKey(it.case_id, ref.doc_id)]" class="rb-sel">
              <option :value="0">跳过（暂不重绑）</option>
              <option v-for="c in ref.candidates" :key="c.doc_id" :value="c.doc_id">
                {{ c.filename }}（#{{ c.doc_id }} · {{ c.kb_name || '未知库' }}）{{ c.doc_id === ref.suggest_doc_id ? ' · 推荐' : '' }}
              </option>
            </select>
            <span v-if="!ref.candidates.length" class="hint" style="margin:0">未找到同名文档，可先重新上传再刷新</span>
            <span v-else-if="ref.candidates.length > 1" class="hint" style="margin:0">有 {{ ref.candidates.length }} 个同名文档，请确认</span>
          </div>
        </div>
      </div>
      <div class="row modal-foot">
        <span class="hint" v-if="!rebindCount" style="margin-right:auto">还没有选择要重绑的目标</span>
        <span class="hint" v-else style="margin-right:auto">将重绑 {{ rebindCount }} 处期望文档引用</span>
        <button class="secondary" @click="rebindOpen = false">取消</button>
        <button class="primary" :disabled="!rebindCount || rebinding" @click="applyRebind">
          {{ rebinding ? '重绑中…' : '确认重绑' }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useEval } from './context'

const { staleRefs, rebindOpen, rebindChoice, rebindCount, rebinding, rbKey, applyRebind } = useEval()
</script>

<style scoped>
.modal-foot { justify-content: flex-end; margin-top: 18px; }
.rebind-list { max-height: 50vh; overflow: auto; display: flex; flex-direction: column; gap: 10px; }
.rb-item { border: 1px solid var(--line); border-radius: var(--radius-sm); padding: 10px 12px; background: #fff; }
.rb-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
.rb-query { font-weight: 600; }
.rb-ref { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 4px 0; }
.rb-old { color: var(--danger); font-size: 12.5px; }
.rb-arrow { color: var(--muted); }
.rb-sel { min-width: 260px; max-width: 100%; padding: 5px 8px; font-size: 12.5px; border: 1px solid var(--line); border-radius: 8px; background: #fff; }
</style>
