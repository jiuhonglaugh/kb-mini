<template>
  <!-- 基本信息 -->
  <section class="ard-meta">
    <div class="meta-item">
      <span class="meta-k">用户</span>
      <span class="meta-v"><span class="mini-avatar">{{ (log.username || '?').slice(0, 1).toUpperCase() }}</span>{{ log.username || '—' }}</span>
    </div>
    <div class="meta-item">
      <span class="meta-k">时间</span>
      <span class="meta-v mono">{{ fmtTime(log.created_at) }}</span>
    </div>
    <div class="meta-item">
      <span class="meta-k">空间</span>
      <span class="meta-v">{{ log.team_name || '个人空间' }}</span>
    </div>
    <div class="meta-item">
      <span class="meta-k">来源 IP</span>
      <span class="meta-v mono">{{ log.ip || '—' }}</span>
    </div>
    <div class="meta-item span-2" v-if="log.kb_display_name || log.kb_name">
      <span class="meta-k">命中知识库</span>
      <span class="meta-v kb-v" :title="log.kb_display_name || log.kb_name">
        <BookOpen :size="13" /> {{ log.kb_display_name || log.kb_name }}
      </span>
    </div>
    <div class="meta-item span-2 lg-span-1">
      <span class="meta-k">详情</span>
      <span class="meta-v muted-v" :title="log.detail">{{ log.detail || '—' }}</span>
    </div>
  </section>

  <!-- 查询语句 -->
  <section v-if="queryText" class="ard-query">
    <div class="q-label"><Search :size="13" /> 查询语句</div>
    <div class="q-text">{{ queryText }}</div>
  </section>

  <!-- 汇总指标 -->
  <section class="ard-stats">
    <div class="stat">
      <div class="stat-num">{{ log.hit_count || 0 }}</div>
      <div class="stat-lbl">命中片段</div>
    </div>
    <div class="stat">
      <div class="stat-num primary">{{ fmt(log.top_score) }}</div>
      <div class="stat-lbl">{{ reranked ? '最高精排分' : '最高召回分' }}</div>
    </div>
    <div class="stat">
      <div class="stat-num">{{ fmt(log.avg_score) }}</div>
      <div class="stat-lbl">平均分</div>
    </div>
    <div class="stat" :class="{ warn: Number(log.low_count || 0) > 0 }">
      <div class="stat-num">{{ log.low_count || 0 }}</div>
      <div class="stat-lbl">低分片段（&lt; {{ fmtLine }}）</div>
    </div>
  </section>

  <!-- 重排说明 -->
  <div v-if="rerankNote" class="ard-rerank" :class="rerankNote.kind">
    <component :is="rerankNote.kind === 'ok' ? Sparkles : TriangleAlert" :size="14" />
    <span>{{ rerankNote.text }}</span>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { Search, BookOpen, Sparkles, TriangleAlert } from 'lucide-vue-next'
import { time as fmtTime } from '../../utils/format'
import { useAudit } from './context'

const { log, queryText, fmt, fmtLine, reranked, rerankNote } = useAudit()
</script>

<style scoped>
/* 基本信息 */
.ard-meta {
  display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px 14px;
  background: #fff; border: 1px solid var(--line); border-radius: 13px; padding: 13px 15px;
  box-shadow: 0 2px 10px rgba(30, 40, 80, .04);
}
.meta-item { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.meta-item.span-2 { grid-column: span 4; }
.meta-k { font-size: 11px; color: var(--muted); font-weight: 600; }
.meta-v {
  font-size: 12.5px; color: var(--text); display: inline-flex; align-items: center; gap: 6px;
  min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.meta-v.mono { font-variant-numeric: tabular-nums; }
.meta-v.muted-v { color: var(--text-2); }
.meta-v.kb-v { color: var(--primary); font-weight: 600; }
.mini-avatar {
  width: 20px; height: 20px; border-radius: 50%; flex-shrink: 0;
  background: linear-gradient(135deg, #7c6cf0, #a78bfa); color: #fff;
  display: inline-flex; align-items: center; justify-content: center; font-size: 10px; font-weight: 700;
}

/* 查询语句 */
.ard-query {
  background: linear-gradient(135deg, #f5f2ff, #fbf8ff);
  border: 1px solid #e3dbff; border-radius: 12px; padding: 11px 14px;
}
.q-label { display: inline-flex; align-items: center; gap: 5px; font-size: 11.5px; font-weight: 700; color: #6b53c9; margin-bottom: 4px; }
.q-text { font-size: 13.5px; color: var(--text); line-height: 1.65; word-break: break-word; user-select: text; }

/* 汇总指标 */
.ard-stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
.stat {
  background: #fff; border: 1px solid var(--line); border-radius: 12px;
  padding: 11px 12px; display: flex; flex-direction: column; gap: 2px;
  box-shadow: 0 2px 10px rgba(30, 40, 80, .04);
}
.stat-num { font-size: 19px; font-weight: 800; color: var(--text); font-variant-numeric: tabular-nums; line-height: 1.25; }
.stat-num.primary { color: var(--primary); }
.stat.warn { border-color: #ffd591; background: #fffaf0; }
.stat.warn .stat-num { color: #d08a1e; }
.stat-lbl { font-size: 11px; color: var(--muted); }

/* 重排说明 */
.ard-rerank {
  display: flex; align-items: flex-start; gap: 7px;
  font-size: 12.5px; line-height: 1.6; padding: 9px 12px; border-radius: 10px;
}
.ard-rerank svg { flex-shrink: 0; margin-top: 2px; }
.ard-rerank.ok { background: #eefbf6; border: 1px solid #b8ecd8; color: #0e7a5f; }
.ard-rerank.warn { background: #fff7e6; border: 1px solid #ffd591; color: #a86a00; }
.ard-rerank.plain { background: #fff; border: 1px solid var(--line); color: var(--text-2); }

@media (max-width: 640px) {
  .ard-meta { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ard-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .meta-item.span-2 { grid-column: span 2; }
}
</style>
