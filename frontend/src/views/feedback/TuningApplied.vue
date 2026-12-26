<template>
  <!-- 调参应用记录与效果验证（闭环）：应用后自动对比前后各 N 天 -->
  <div v-if="applications.length" class="applied-wrap">
    <div class="applied-title">
      调参应用记录与效果验证
      <span class="hint">应用后自动对比前后各 {{ applications[0].verify.window_days }} 天的反馈与召回质量</span>
    </div>
    <div v-for="a in applications" :key="a.id" class="applied-item" :class="'av-' + a.verify.verdict">
      <div class="ap-head">
        <span class="ap-verdict">{{ a.verify.label }}</span>
        <b class="ap-rule">{{ a.code ? (a.code + ' · ' + (a.rule_name || '调参应用')) : '调参应用' }}</b>
        <span class="ap-meta">{{ a.username || ('用户 #' + a.user_id) }} · {{ a.applied_at }}<template v-if="a.reverted_at"> · 撤销于 {{ a.reverted_at }}</template></span>
        <span class="spacer"></span>
        <button v-if="a.status !== 'reverted'" class="sm danger" :disabled="applyingRevert === a.id" @click="revertApplication(a)">{{ applyingRevert === a.id ? '撤销中…' : '撤销应用' }}</button>
      </div>
      <div class="ap-changes">
        变更：<span v-for="(v, k) in a.changes" :key="k" class="ap-chg">{{ fieldLabel(k) }} → {{ fieldValue(k, v) }}</span>
      </div>
      <div class="ap-metrics">
        <div class="apm">
          <span>有帮助率</span>
          <b>{{ pct(a.verify.before.helpful_rate) }} → {{ pct(a.verify.after.helpful_rate) }}</b>
          <em>反馈 {{ a.verify.before.feedback_total }} → {{ a.verify.after.feedback_total }} 条</em>
        </div>
        <div class="apm">
          <span>未命中率</span>
          <b>{{ pct(a.verify.before.no_hit_rate) }} → {{ pct(a.verify.after.no_hit_rate) }}</b>
          <em>调用 {{ a.verify.before.calls }} → {{ a.verify.after.calls }} 次</em>
        </div>
        <div class="apm">
          <span>平均 top1 分</span>
          <b>{{ fmtOpt(a.verify.before.avg_top) }} → {{ fmtOpt(a.verify.after.avg_top) }}</b>
          <em>低分占比 {{ pct(a.verify.before.low_ratio) }} → {{ pct(a.verify.after.low_ratio) }}</em>
        </div>
      </div>
      <div class="ap-conclusion">
        {{ a.verify.conclusion }}<template v-if="a.verify.advice"> <span class="muted">{{ a.verify.advice }}</span></template>
      </div>
      <div class="ap-foot">
        <span v-if="a.verify.ab_after" class="ap-ab">应用后 A/B 评测 #{{ a.verify.ab_after.run_id }}：ΔMRR {{ signed(a.verify.ab_after.delta_mrr) }} · ΔRecall@K {{ signed(a.verify.ab_after.delta_recall) }}</span>
        <span v-else class="hint" style="margin:0">应用后还没跑过 A/B 评测，可去评测页对比应用前后的检索质量</span>
        <span class="spacer"></span>
        <router-link to="/eval" class="ghost btn-link-out">去评测验证 →</router-link>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useFb } from './context'
import { pct, score as fmtOpt, signed } from '../../utils/format'
import { fieldLabel, fieldValue } from './helpers'

const { applications, applyingRevert, revertApplication } = useFb()
</script>

<style scoped>
/* ---- 调参应用记录与效果验证（闭环） ---- */
.applied-wrap { margin-top: 18px; border-top: 1px dashed var(--line); padding-top: 14px; }
.applied-title { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; font-size: 13.5px; font-weight: 650; color: var(--text); margin-bottom: 10px; }
.applied-title .hint { font-weight: 400; margin: 0; font-size: 12px; }
.applied-item { border: 1px solid var(--line); border-left: 3px solid var(--muted); border-radius: var(--radius-sm); padding: 11px 13px; background: #fff; margin-bottom: 10px; }
.applied-item.av-improved { border-left-color: var(--ok); }
.applied-item.av-worse { border-left-color: var(--danger); }
.applied-item.av-observing { border-left-color: var(--warn); }
.ap-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 7px; }
.ap-verdict { font-size: 11px; font-weight: 700; padding: 2px 9px; border-radius: 20px; background: var(--line-soft); color: var(--text-2); }
.av-improved .ap-verdict { background: #e9f9f0; color: var(--ok); }
.av-worse .ap-verdict { background: var(--danger-soft); color: var(--danger); }
.av-observing .ap-verdict { background: #fff7e6; color: #a86a00; }
.ap-rule { font-size: 13px; color: var(--text); }
.ap-meta { font-size: 11.5px; color: var(--muted); }
.ap-head .spacer { flex: 1; }
.ap-changes { font-size: 12px; color: var(--text-2); display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 8px; }
.ap-chg { background: var(--primary-soft); color: var(--primary); border-radius: 6px; padding: 1px 8px; font-weight: 600; }
.ap-metrics { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin-bottom: 8px; }
.apm { background: #fafbff; border: 1px solid var(--line); border-radius: 8px; padding: 7px 10px; min-width: 0; }
.apm span { display: block; font-size: 11px; color: var(--muted); }
.apm b { display: block; font-size: 13px; color: var(--text); margin: 2px 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.apm em { display: block; font-style: normal; font-size: 11px; color: var(--muted); }
.ap-conclusion { font-size: 12.5px; color: var(--text-2); line-height: 1.6; margin-bottom: 7px; }
.ap-conclusion .muted { color: var(--muted); }
.ap-foot { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: 12px; }
.ap-foot .spacer { flex: 1; }
.ap-ab { color: var(--text-2); }
.btn-link-out { display: inline-flex; align-items: center; gap: 4px; text-decoration: none; border: 1px solid var(--line); background: #fff; color: var(--text); border-radius: 8px; padding: 6px 12px; font-size: 12.5px; font-weight: 500; white-space: nowrap; }
.btn-link-out:hover { border-color: var(--primary); color: var(--primary); text-decoration: none; }

@media (max-width: 720px) { .ap-metrics { grid-template-columns: 1fr; } }
</style>
