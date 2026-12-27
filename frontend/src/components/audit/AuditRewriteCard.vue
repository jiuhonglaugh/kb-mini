<template>
  <section v-if="rw && (rw.enabled || rw.applied)" class="ard-rw" :class="{ ok: rw.applied }">
    <div class="rw-head">
      <div class="rw-title">
        <Brain :size="14" /> 问题改写
        <span class="rw-mode">{{ rewriteModeLabel(rw.mode) }}</span>
      </div>
      <span class="rw-badge" :class="rw.applied ? 'on' : 'off'">{{ rw.applied ? '已生效' : '未生效' }}</span>
    </div>

    <template v-if="rw.applied">
      <div class="rw-row">
        <span class="rw-k">原始问题</span>
        <span class="rw-orig">{{ queryText }}</span>
      </div>
      <div class="rw-row">
        <span class="rw-k">改写查询</span>
        <div class="rw-variants">
          <div v-for="(v, i) in rw.variants" :key="i" class="rw-item">
            <span class="rw-idx">{{ i + 1 }}</span>
            <span class="rw-q">{{ v.query }}</span>
            <span class="rw-stat">命中 {{ v.hit_count }} 条<template v-if="v.top_score"> · top {{ fmt(v.top_score) }}</template></span>
          </div>
          <div v-if="!rw.variants.length" class="rw-none">无改写查询记录</div>
        </div>
      </div>
      <div class="rw-foot">
        <span v-if="rw.model">模型 {{ rw.model }}</span>
        <span v-if="rw.elapsed_ms">耗时 {{ rw.elapsed_ms }}ms</span>
        <span>{{ rewriteSourceLabel(rw.source, rw.token_name) }}</span>
      </div>
      <p class="rw-tip">原始问题始终参与召回；改写查询只做补充，合并时同一片段取最高分（片段「由改写命中」可对照改写查询）。</p>
    </template>
    <p v-else class="rw-reason">未生效：{{ rewriteReasonLabel(rw.fallback_reason) || '未触发' }}</p>
  </section>
</template>

<script setup>
import { Brain } from 'lucide-vue-next'
import { useAudit } from './context'
import { rewriteModeLabel, rewriteSourceLabel, rewriteReasonLabel } from './helpers'

const { snapshotRewrite: rw, queryText, fmt } = useAudit()
</script>

<style scoped>
.ard-rw {
  background: #fff; border: 1px solid var(--line); border-radius: 13px; padding: 12px 14px;
  display: flex; flex-direction: column; gap: 8px;
  box-shadow: 0 2px 10px rgba(30, 40, 80, .04);
}
.ard-rw.ok { border-color: #d9c9ff; background: linear-gradient(135deg, #faf7ff, #ffffff); }
.rw-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.rw-title { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; font-weight: 700; color: #5b3fb5; }
.rw-mode { font-size: 11px; font-weight: 600; color: #6b53c9; background: #efe9ff; border-radius: 6px; padding: 1px 7px; }
.rw-badge { font-size: 11px; font-weight: 700; border-radius: 7px; padding: 2px 8px; flex-shrink: 0; }
.rw-badge.on { background: #e0f5f0; color: #0e7a5f; }
.rw-badge.off { background: #fff4e0; color: #b26b00; }
.rw-row { display: flex; gap: 10px; align-items: flex-start; }
.rw-k { font-size: 11.5px; color: var(--muted); font-weight: 600; width: 58px; flex-shrink: 0; padding-top: 2px; }
.rw-orig { font-size: 13px; color: var(--text); line-height: 1.6; word-break: break-word; }
.rw-variants { display: flex; flex-direction: column; gap: 6px; min-width: 0; flex: 1; }
.rw-item { display: flex; align-items: center; gap: 7px; background: #fff; border: 1px solid #e7ddff; border-radius: 9px; padding: 6px 9px; min-width: 0; }
.rw-idx {
  width: 17px; height: 17px; border-radius: 50%; flex-shrink: 0;
  background: #efe9ff; color: #6b53c9; font-size: 10.5px; font-weight: 700;
  display: inline-flex; align-items: center; justify-content: center;
}
.rw-q { font-size: 12.5px; color: var(--text); flex: 1; min-width: 0; word-break: break-word; line-height: 1.5; }
.rw-stat { font-size: 11px; color: var(--muted); white-space: nowrap; flex-shrink: 0; font-variant-numeric: tabular-nums; }
.rw-none { font-size: 12px; color: var(--muted); }
.rw-foot { display: flex; flex-wrap: wrap; gap: 4px 12px; font-size: 11.5px; color: var(--muted); }
.rw-tip { margin: 0; font-size: 11.5px; color: var(--muted); line-height: 1.55; }
.rw-reason { margin: 0; font-size: 12.5px; color: #a86a00; line-height: 1.6; }
</style>
