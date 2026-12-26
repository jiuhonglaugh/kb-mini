<template>
  <!-- 用例编辑弹窗 -->
  <div v-if="caseModal" class="modal-mask" @click.self="caseModal = false">
    <div class="modal wide">
      <h3>{{ caseForm.id ? '编辑用例' : '添加用例' }}</h3>
      <div class="field"><label>问题</label><input v-model="caseForm.query" placeholder="输入用户可能会问的问题" /></div>
      <div class="field">
        <label>期望命中文档（可选，按 doc_id 精确匹配）</label>
        <div class="hint" style="margin-bottom:6px">选择本问题应该召回的文档；留空则使用下方关键词判据。</div>
        <div class="doc-picker">
          <label v-for="d in pickableDocs" :key="d.id" class="doc-opt">
            <input type="checkbox" :value="d.id" v-model="caseForm.doc_ids" />
            <span>{{ d.filename }}</span>
            <span class="kb-type" :class="d.kb_type">{{ d.kb_type === 'team' ? '团队' : '个人' }}</span>
            <span class="muted">· {{ d.kb_name }}</span>
          </label>
          <div v-if="!pickableDocs.length" class="hint">暂无可选文档</div>
        </div>
      </div>
      <div class="field">
        <label>期望关键词（可选，多个用 | 或空格分隔，命中任一即算相关）</label>
        <input v-model="caseForm.expected_kw" placeholder="例如：年假 | 请假流程" />
      </div>
      <div class="field"><label>备注（可选）</label><input v-model="caseForm.note" /></div>
      <div class="row modal-foot">
        <button class="secondary" @click="caseModal = false">取消</button>
        <button class="primary" :disabled="!caseForm.query.trim() || (!caseForm.doc_ids.length && !caseForm.expected_kw.trim())" @click="saveCase">保存</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useEval } from './context'

const { caseModal, caseForm, pickableDocs, saveCase } = useEval()
</script>

<style scoped>
.modal.wide { max-width: 660px; }
.field { margin-bottom: 14px; }
.field label { display: block; margin-bottom: 6px; }
.doc-picker { max-height: 190px; overflow: auto; border: 1px solid var(--line); border-radius: var(--radius-sm); padding: 8px; }
.doc-opt { display: flex; align-items: center; gap: 8px; padding: 5px 6px; border-radius: 6px; cursor: pointer; }
.doc-opt:hover { background: var(--line-soft); }
.doc-opt input { width: auto; }
.kb-type { font-size: 11px; line-height: 1; padding: 3px 6px; border-radius: 5px; flex-shrink: 0; font-weight: 600; }
.kb-type.personal { background: #eef2ff; color: #4f46e5; }
.kb-type.team { background: #e6f7f1; color: #0e7a5f; }
.modal-foot { justify-content: flex-end; margin-top: 18px; }
</style>
