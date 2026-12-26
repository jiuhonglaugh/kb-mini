<template>
  <!-- 转为评测用例弹窗 -->
  <div v-if="conv.open" class="modal-mask" @click.self="closeConv">
    <div class="modal wide">
      <h3>转为评测用例</h3>
      <div class="conv-q"><span class="muted">问题：</span>{{ conv.query }}</div>
      <div class="field">
        <label>目标评测集（仅自己的评测集）</label>
        <select v-model.number="conv.dataset_id">
          <option :value="0" disabled>请选择评测集</option>
          <option v-for="d in myDatasets" :key="d.id" :value="d.id">{{ d.name }}（{{ d.case_count }} 用例）</option>
        </select>
        <div v-if="!myDatasets.length" class="hint">你还没有评测集，<router-link to="/eval" @click="conv.open = false">去「检索评测」新建一个</router-link>。</div>
      </div>
      <div class="field">
        <label>期望命中文档（可选，按 doc_id 精确匹配）</label>
        <div v-if="convDocs.length" class="doc-picker">
          <label v-for="d in convDocs" :key="d.id" class="doc-opt">
            <input type="checkbox" :value="d.id" v-model="conv.doc_ids" />
            <span>{{ d.filename }}</span>
          </label>
        </div>
        <div v-else class="hint" style="margin-top:0">该反馈未关联单个可访问的知识库（或库内暂无文档），请用下方关键词作判据。</div>
      </div>
      <div class="field">
        <label>期望关键词（可选，多个用 | 或空格分隔，命中任一即算相关）</label>
        <input v-model="conv.expected_kw" placeholder="例如：年假 | 请假流程" />
      </div>
      <div class="field">
        <label>备注（可选）</label>
        <input v-model="conv.note" placeholder="补充说明，如正确答案的出处" />
      </div>
      <div class="hint" style="margin-top:-4px">期望文档与期望关键词至少填一项；转入后该差评会标记为已处理。</div>
      <div class="row modal-foot">
        <button class="secondary" @click="closeConv">取消</button>
        <button class="primary" :disabled="!canConvert || conv.saving" @click="doConvert">{{ conv.saving ? '提交中…' : '转为用例' }}</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useFb } from './context'

const { conv, myDatasets, convDocs, canConvert, closeConv, doConvert } = useFb()
</script>

<style scoped>
.modal.wide { max-width: 640px; }
.field { margin-bottom: 14px; }
.field label { display: block; margin-bottom: 6px; font-size: 13px; color: var(--text-2); }
.field select, .field input { width: 100%; }
.modal-foot { justify-content: flex-end; margin-top: 16px; }
.conv-q { padding: 10px 12px; background: var(--line-soft); border-radius: 9px; font-size: 13.5px; margin-bottom: 14px; word-break: break-word; }
.doc-picker { max-height: 170px; overflow: auto; border: 1px solid var(--line); border-radius: var(--radius-sm); padding: 8px; }
.doc-opt { display: flex; align-items: center; gap: 8px; padding: 5px 6px; border-radius: 6px; cursor: pointer; font-size: 13px; }
.doc-opt:hover { background: var(--line-soft); }
.doc-opt input { width: auto; }
</style>
