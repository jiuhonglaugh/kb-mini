<template>
  <div>
    <div v-if="tuneOverviewLoading && !tuningOverview" class="empty-mini">加载调参建议中…</div>
    <div v-else-if="!tuningItems.length" class="empty">
      <div class="emoji">🧭</div>
      当前空间内还没有可分析的反馈或检索记录<br />
      <span class="hint">先在知识库里正常问答/检索，或收集一些反馈后再来查看</span>
    </div>
    <div v-else class="tune-grid">
      <!-- 左：知识库列表 -->
      <div class="tune-list">
        <div
          v-for="it in tuningItems" :key="it.kb_id"
          class="tune-item" :class="{ active: tuneKbId === it.kb_id }"
          @click="selectKb(it.kb_id)"
        >
          <div class="ti-top">
            <b>{{ it.kb_name }}</b>
            <span v-if="it.suggestion_count" class="sev-badge" :class="'sev-' + it.top_severity">{{ sevLabel(it.top_severity) }} · {{ it.suggestion_count }} 项</span>
            <span v-else class="sev-badge sev-ok">无建议</span>
          </div>
          <div class="ti-sub">反馈 {{ it.feedback_total }}（差评 {{ it.down }}） · 有帮助率 {{ pct(it.helpful_rate) }}</div>
          <div class="ti-sub">检索 {{ it.calls }} 次 · 无命中率 {{ pct(it.no_hit_rate) }}<template v-if="it.down_unhandled"> · <span class="warn-txt">未处理差评 {{ it.down_unhandled }}</span></template></div>
        </div>
      </div>

      <!-- 右：单库详情 -->
      <div class="tune-detail">
        <div v-if="tuneLoading" class="empty-mini">加载中…</div>
        <template v-else-if="tune">
          <div class="td-head">
            <div>
              <h3>{{ tune.kb_name }}</h3>
              <div class="hint" style="margin-top:2px">统计窗口近 {{ tune.window_days }} 天 · 生成于 {{ fmtTime(tune.generated_at) }}</div>
            </div>
            <router-link :to="'/kb/' + tune.kb_id" class="ghost btn-link-out">打开知识库</router-link>
          </div>

          <div class="mini-stats">
            <div class="ms">
              <span>用户反馈</span>
              <b>{{ tune.sample.feedback_total }}</b>
              <em>好评 {{ tune.sample.up }} · 差评 {{ tune.sample.down }}</em>
            </div>
            <div class="ms">
              <span>有帮助率</span>
              <b :class="{ low: tune.sample.helpful_rate != null && tune.sample.helpful_rate < 0.6 }">{{ pct(tune.sample.helpful_rate) }}</b>
              <em>未处理差评 {{ tune.sample.down_unhandled }}</em>
            </div>
            <div class="ms">
              <span>检索 / 问答调用</span>
              <b>{{ tune.sample.calls }}</b>
              <em>未命中 {{ tune.sample.no_hit_calls }}（{{ pct(tune.sample.no_hit_rate) }}）</em>
            </div>
            <div class="ms">
              <span>未重排轨 top1</span>
              <b :class="{ low: trackLow(tune.sample.plain, tune.current.recall_low_line) }">{{ fmtOpt(tune.sample.plain.avg_top) }}</b>
              <em>低分占比 {{ pct(tune.sample.plain.low_ratio) }} · {{ tune.sample.plain.calls }} 次</em>
            </div>
            <div class="ms">
              <span>已重排轨 top1</span>
              <b :class="{ low: trackLow(tune.sample.rerank, tune.current.rerank_low_line) }">{{ fmtOpt(tune.sample.rerank.avg_top) }}</b>
              <em>低分占比 {{ pct(tune.sample.rerank.low_ratio) }} · {{ tune.sample.rerank.calls }} 次</em>
            </div>
          </div>

          <div class="cur-cfg">
            <span class="cfg-item">重排接口：<b>{{ tune.current.resolved_profile ? tune.current.resolved_profile.name : '未启用' }}</b><template v-if="tune.current.resolved_profile && tune.current.resolved_profile.model">（{{ tune.current.resolved_profile.model }}）</template></span>
            <span class="cfg-item">库级绑定：<b>{{ tune.current.rerank_profile_id ? (tune.current.rerank_profile_name || ('接口 #' + tune.current.rerank_profile_id)) : '自动解析' }}</b></span>
            <span class="cfg-item">候选倍率：<b>{{ tune.current.effective_multiplier }}</b></span>
            <span class="cfg-item">精排过滤线：<b>{{ tune.current.effective_min_score }}</b></span>
            <span class="cfg-item">参考线：未重排 <b>{{ tune.current.recall_low_line }}</b> · 已重排 <b>{{ tune.current.rerank_low_line }}</b></span>
            <span v-if="tune.sample.latest_ab" class="cfg-item">最近 A/B：#{{ tune.sample.latest_ab.run_id }} ΔMRR {{ signed(tune.sample.latest_ab.delta_mrr) }} · ΔRecall {{ signed(tune.sample.latest_ab.delta_recall) }} · Δ耗时 {{ tune.sample.latest_ab.delta_elapsed_ms }} ms</span>
            <span v-if="!tune.current.rerank_enabled_setting" class="cfg-item warn-txt">⚠ 系统设置中「启用重排序」为关闭，应用建议后还需前往开启</span>
          </div>

          <div v-if="!tune.suggestions.length" class="empty-mini">当前没有需要调整的项目，保持现状即可 ✓</div>
          <div v-else class="sugg-list">
            <div v-for="s in tune.suggestions" :key="s.code" class="sugg" :class="'card-' + s.severity">
              <div class="sg-head">
                <span class="sev-badge" :class="'sev-' + s.severity">{{ sevLabel(s.severity) }}</span>
                <b class="sg-title">{{ s.title }}</b>
                <code class="sg-code">{{ s.code }}</code>
              </div>
              <p class="sg-summary">{{ s.summary }}</p>
              <div class="sg-ev">
                <span v-for="(e, i) in s.evidence" :key="i" class="ev-item"><em>{{ e.label }}</em>{{ e.value }}</span>
              </div>
              <div class="sg-change">
                <span class="from">{{ s.current }}</span>
                <span class="arrow">→</span>
                <span class="to">{{ s.suggested }}</span>
              </div>
              <div class="sg-foot">
                <template v-if="s.action === 'apply' && s.apply">
                  <button class="primary small" :disabled="applying === s.code" @click="applySuggestion(s)">{{ applying === s.code ? '应用中…' : '一键应用' }}</button>
                  <span class="hint" style="margin:0">仅修改本库的重排配置（{{ changeSummary(s.apply) }}），即时生效</span>
                </template>
                <template v-else-if="s.link">
                  <router-link :to="s.link.route" class="ghost btn-link-out">{{ s.link.label }} →</router-link>
                  <span v-if="s.action === 'manual'" class="hint" style="margin:0">需人工处理，完成后再回来查看</span>
                </template>
                <span v-else-if="s.action === 'manual'" class="hint" style="margin:0">需人工处理，完成后再回来查看</span>
                <span v-else class="hint" style="margin:0">{{ s.action === 'none' ? '暂无需操作' : '' }}</span>
              </div>
            </div>
          </div>

          <TuningApplied />
        </template>
        <div v-else class="empty-mini">从左侧选择知识库查看调参建议</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useFb } from './context'
import { pct, time as fmtTime, score as fmtOpt, signed } from '../../utils/format'
import { trackLow, sevLabel, changeSummary } from './helpers'
import TuningApplied from './TuningApplied.vue'

const {
  tuneOverviewLoading, tuningOverview, tuningItems, tuneKbId, tune, tuneLoading,
  applying, selectKb, applySuggestion,
} = useFb()
</script>

<style scoped>
.empty-mini { color: var(--muted); font-size: 13px; text-align: center; padding: 28px 0; }

/* 调参 */
.tune-grid { display: grid; grid-template-columns: 270px minmax(0, 1fr); gap: 16px; align-items: start; }
.tune-list { display: flex; flex-direction: column; gap: 8px; }
.tune-item { padding: 11px 12px; border: 1px solid var(--line); border-radius: var(--radius-sm); cursor: pointer; transition: .16s; background: #fff; }
.tune-item:hover { border-color: #c7cbe0; background: #fafbff; }
.tune-item.active { border-color: var(--primary); background: var(--primary-soft); }
.ti-top { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.ti-top b { font-size: 13.5px; color: var(--text); }
.ti-sub { font-size: 11.5px; color: var(--muted); margin-top: 4px; line-height: 1.5; }
.warn-txt { color: var(--warn); }
.tune-detail { min-width: 0; }
.td-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 12px; flex-wrap: wrap; }
.td-head h3 { font-size: 17px; }
.btn-link-out { display: inline-flex; align-items: center; gap: 4px; text-decoration: none; border: 1px solid var(--line); background: #fff; color: var(--text); border-radius: 8px; padding: 6px 12px; font-size: 12.5px; font-weight: 500; white-space: nowrap; }
.btn-link-out:hover { border-color: var(--primary); color: var(--primary); text-decoration: none; }
.mini-stats { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 9px; margin-bottom: 12px; }
.ms { background: var(--bg); border-radius: 9px; padding: 9px 10px; min-width: 0; }
.ms span { display: block; font-size: 11px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ms b { display: block; font-size: 17px; font-weight: 700; margin-top: 2px; color: var(--text); }
.ms b.low { color: var(--danger); }
.ms em { display: block; font-style: normal; font-size: 10.5px; color: var(--muted); margin-top: 2px; line-height: 1.4; }
.cur-cfg { display: flex; flex-wrap: wrap; gap: 6px 14px; padding: 9px 12px; background: #fafbff; border: 1px dashed var(--line); border-radius: 9px; font-size: 12px; color: var(--text-2); margin-bottom: 12px; }
.cfg-item b { color: var(--text); font-weight: 600; }

.sugg-list { display: flex; flex-direction: column; gap: 12px; }
.sugg { border: 1px solid var(--line); border-left: 3px solid var(--muted); border-radius: var(--radius-sm); padding: 12px 14px; background: #fff; }
.sugg.card-high { border-left-color: var(--danger); }
.sugg.card-medium { border-left-color: var(--warn); }
.sugg.card-info { border-left-color: #8a90a6; }
.sg-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 6px; }
.sg-title { font-size: 14px; color: var(--text); }
.sg-code { margin-left: auto; font-size: 11px; background: var(--line-soft); color: var(--muted); padding: 1px 6px; border-radius: 5px; }
.sev-badge { font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 10px; white-space: nowrap; }
.sev-badge.sev-high { background: var(--danger-soft); color: var(--danger); }
.sev-badge.sev-medium { background: var(--warn-soft); color: var(--warn); }
.sev-badge.sev-info { background: var(--line-soft); color: var(--text-2); }
.sev-badge.sev-ok { background: #e8f5ee; color: var(--ok); font-weight: 600; }
.sg-summary { font-size: 12.5px; color: var(--text-2); line-height: 1.65; margin: 0 0 8px; }
.sg-ev { display: flex; flex-wrap: wrap; gap: 5px 8px; margin-bottom: 9px; }
.ev-item { font-size: 11.5px; background: var(--bg); border: 1px solid var(--line-soft); border-radius: 6px; padding: 3px 8px; color: var(--text); }
.ev-item em { font-style: normal; color: var(--muted); margin-right: 5px; }
.sg-change { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; font-size: 12.5px; margin-bottom: 10px; }
.sg-change .from { color: var(--muted); text-decoration: line-through; text-decoration-color: rgba(0,0,0,.25); }
.sg-change .arrow { color: var(--primary); font-weight: 700; }
.sg-change .to { color: var(--primary); font-weight: 650; }
.sg-foot { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }

@media (max-width: 1180px) {
  .mini-stats { grid-template-columns: repeat(3, 1fr); }
}
@media (max-width: 860px) {
  .tune-grid { grid-template-columns: 1fr; }
  .tune-list { flex-direction: row; overflow-x: auto; padding-bottom: 4px; }
  .tune-item { min-width: 210px; }
  .mini-stats { grid-template-columns: repeat(2, 1fr); }
}
</style>
