<template>
  <!-- 左栏：评测集列表 -->
  <div class="card ds-card">
    <div class="section-title">
      <h3>📁 评测集</h3>
      <button class="small primary" @click="openDsModal()">＋ 新建</button>
    </div>
    <div class="type-filter">
      <label class="tf-check"><input type="checkbox" v-model="showPersonal" /> <span>个人知识库</span></label>
      <label class="tf-check"><input type="checkbox" v-model="showTeam" /> <span>团队知识库</span></label>
      <span v-if="!showPersonal && !showTeam" class="tf-warn">请至少勾选一类</span>
    </div>
    <div v-if="!datasets.length" class="empty" style="padding:28px 10px">
      <div class="emoji">🧪</div>
      还没有评测集<br /><span class="hint">新建一个，添加问题和期望命中文档/关键词</span>
      <div class="empty-actions">
        <button class="primary small" @click="openDsModal()">＋ 新建评测集</button>
      </div>
    </div>
    <div v-else-if="!visibleDatasets.length" class="empty" style="padding:22px 10px">
      <div class="emoji">🔎</div>
      当前勾选的类型下没有评测集<br /><span class="hint">切换上方的「个人知识库 / 团队知识库」筛选</span>
    </div>
    <div v-else class="ds-list">
      <div
        v-for="d in visibleDatasets" :key="d.id"
        class="ds-item" :class="{ active: currentDs && currentDs.id === d.id }"
        @click="selectDataset(d.id)"
      >
        <div class="ds-name">
          {{ d.name }}
          <span class="kb-type" :class="dsType(d)">{{ dsTypeText(dsType(d)) }}</span>
        </div>
        <div class="ds-sub">
          <span>{{ d.case_count }} 用例</span>
          <span>·</span>
          <span>{{ d.run_count }} 次运行</span>
          <span v-if="d.owner" class="tag amber">他人</span>
        </div>
        <div v-if="d.last_run_at" class="ds-time">最近 {{ fmtTime(d.last_run_at) }}</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useEval } from './context'
import { fmtTime } from './helpers'

const { datasets, visibleDatasets, currentDs, showPersonal, showTeam, dsType, dsTypeText, selectDataset, openDsModal } = useEval()
</script>

<style scoped>
.ds-card { position: sticky; top: 12px; }
.ds-list { display: flex; flex-direction: column; gap: 8px; }
.ds-item { padding: 11px 12px; border: 1px solid var(--line); border-radius: var(--radius-sm); cursor: pointer; transition: .16s; }
.ds-item:hover { border-color: #c7cbe0; background: #fafbff; }
.ds-item.active { border-color: var(--primary); background: var(--primary-soft); }
.ds-name { font-weight: 650; color: var(--text); display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.type-filter { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
.tf-check { display: inline-flex; align-items: center; gap: 5px; font-size: 12.5px; color: var(--text); cursor: pointer; padding: 3px 9px; border: 1px solid var(--line); border-radius: 999px; background: #fff; user-select: none; }
.tf-check input { width: 14px; height: 14px; margin: 0; accent-color: var(--primary); }
.tf-check:has(input:checked) { border-color: #b9b8f5; background: var(--primary-soft, #eef0ff); color: var(--primary); font-weight: 600; }
.tf-warn { font-size: 12px; color: #a86a00; }
.kb-type { font-size: 11px; line-height: 1; padding: 3px 6px; border-radius: 5px; flex-shrink: 0; font-weight: 600; }
.kb-type.personal { background: #eef2ff; color: #4f46e5; }
.kb-type.team { background: #e6f7f1; color: #0e7a5f; }
.kb-type.cross { background: #f2f3f8; color: #5b6478; }
.ds-sub, .ds-time { display: flex; gap: 6px; align-items: center; font-size: 12px; color: var(--muted); margin-top: 3px; }

@media (max-width: 1080px) {
  .ds-card { position: static; }
}
</style>
