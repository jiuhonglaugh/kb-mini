<template>
  <!-- 片段列表 -->
  <section class="ard-list-head">
    <div class="lh-title">
      <ListOrdered :size="15" />
      召回片段
      <span class="lh-count">{{ items.length }}</span>
    </div>
    <span v-if="items.length" class="lh-hint">点击片段可展开 / 收起全文</span>
  </section>

  <div v-if="!hasSnapshot" class="ard-empty">
    <History :size="22" />
    <div>
      <b>该记录未保存片段快照</b>
      <p>这是升级前的历史记录，仅保留了汇总召回指标；升级后新产生的记录（含 Token / MCP 调用）都会保留完整片段。</p>
    </div>
  </div>

  <div v-else-if="!items.length" class="ard-empty">
    <Inbox :size="22" />
    <div>
      <b>本次查询未命中任何片段</b>
      <p>知识库中没有达到阈值的相关内容，可尝试调整查询词或降低相似度阈值。</p>
    </div>
  </div>

  <RecallHits
    v-else
    :items="items"
    :reranked="snapshotRerank.applied"
    :low-line="lowLine"
    @select="openDetail"
  />
</template>

<script setup>
import { ListOrdered, History, Inbox } from 'lucide-vue-next'
import RecallHits from '../RecallHits.vue'
import { useAudit } from './context'

const { items, hasSnapshot, snapshotRerank, lowLine, openDetail } = useAudit()
</script>

<style scoped>
/* 列表头 */
.ard-list-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 2px; }
.lh-title { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; font-weight: 700; color: var(--text-2); }
.lh-count {
  font-size: 11px; font-weight: 700; color: var(--primary); background: var(--primary-soft);
  border-radius: 9px; padding: 1px 8px;
}
.lh-hint { font-size: 11.5px; color: var(--muted); }

/* 空态 */
.ard-empty {
  display: flex; gap: 12px; align-items: flex-start;
  background: #fff; border: 1px dashed var(--line); border-radius: 13px; padding: 18px 18px;
  color: var(--text-2);
}
.ard-empty b { display: block; font-size: 13.5px; color: var(--text); margin-bottom: 4px; }
.ard-empty p { margin: 0; font-size: 12.5px; line-height: 1.65; }
.ard-empty svg { color: var(--muted); flex-shrink: 0; margin-top: 1px; }
</style>
