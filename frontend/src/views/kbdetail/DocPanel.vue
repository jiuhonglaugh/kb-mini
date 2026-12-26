<template>
  <div class="col-left">
    <div class="card">
      <div class="section-title">
        <h3>📄 文档管理</h3>
        <div class="head-tags" v-if="kb">
          <span class="tag" v-if="kb.embed_profile_name">🔌 {{ kb.embed_profile_name }}</span>
          <span class="tag">{{ kb.embed_model }}</span>
          <span class="tag">{{ kb.embed_dim }} 维</span>
          <span class="tag">块 {{ kb.chunk_size }} / 重叠 {{ kb.chunk_overlap }}</span>
          <span class="muted file-count">共 {{ docsTotal }} 个文件</span>
        </div>
      </div>

      <div v-if="kb?.needs_reindex" class="reindex-notice">
        ⚠ 该知识库的向量化接口已变更，现有向量与新接口不匹配。请对文档执行「重建」后再检索，否则结果不准确。可勾选全部文档后使用「批量重建」。
      </div>

      <UploadBox />
      <DocTable />
    </div>
  </div>
</template>

<script setup>
import { useKb } from './context'
import UploadBox from './UploadBox.vue'
import DocTable from './DocTable.vue'

const { kb, docsTotal } = useKb()
</script>

<style scoped>
.col-left { min-width: 0; min-height: 0; display: flex; flex-direction: column; }
.col-left > .card { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; }
.section-title { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
.section-title h3 { font-size: 16px; }
.head-tags { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; justify-content: flex-end; }
.head-tags .file-count { font-size: 12px; margin-left: 2px; }
.reindex-notice { margin: 14px 0 4px; font-size: 13px; color: var(--warn); background: #fef6e7; border: 1px solid #fde3a7; border-radius: 9px; padding: 10px 12px; line-height: 1.5; }
</style>
