<template>
  <!-- 评测集信息 -->
  <div class="card">
    <div class="section-title">
      <h3>{{ currentDs.name }} <span class="muted">· {{ currentDs.case_count }} 条用例</span></h3>
      <div class="row" style="gap:6px">
        <button class="small ghost" @click="openDsModal(currentDs)">✎ 编辑</button>
        <button class="small danger" @click="removeDataset">删除</button>
      </div>
    </div>
    <p v-if="currentDs.description" class="hint" style="margin:0 0 10px">{{ currentDs.description }}</p>
    <div class="row scope-row">
      <span class="muted">检索范围：</span>
      <span class="tag">{{ kbName(currentDs.kb_id) }}</span>
      <span class="kb-type" :class="dsType(currentDs)">{{ dsTypeText(dsType(currentDs)) }}</span>
      <span class="spacer"></span>
      <span class="hint">判据：期望文档按 doc_id 精确匹配；期望关键词按片段/文件名包含匹配（用 | 或空格分隔，命中任一关键词即算相关）</span>
    </div>
  </div>
</template>

<script setup>
import { useEval } from './context'

const { currentDs, kbName, dsType, dsTypeText, openDsModal, removeDataset } = useEval()
</script>

<style scoped>
.scope-row { flex-wrap: wrap; }
.kb-type { font-size: 11px; line-height: 1; padding: 3px 6px; border-radius: 5px; flex-shrink: 0; font-weight: 600; }
.kb-type.personal { background: #eef2ff; color: #4f46e5; }
.kb-type.team { background: #e6f7f1; color: #0e7a5f; }
.kb-type.cross { background: #f2f3f8; color: #5b6478; }
</style>
