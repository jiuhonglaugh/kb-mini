<template>
  <Teleport to="body">
    <transition name="ard">
      <div v-if="logId" class="ard-mask" @click.self="$emit('close')">
        <aside class="ard-panel" role="dialog" aria-modal="true" aria-label="审计召回明细">
          <!-- 顶部标题 -->
          <header class="ard-head">
            <div class="ard-head-main">
              <div class="ard-kicker">
                <ScrollText :size="13" /> 审计日志 · 召回明细 <span class="ard-id">#{{ logId }}</span>
              </div>
              <div v-if="log" class="ard-badges">
                <code class="ard-action">{{ log.action }}</code>
                <span class="tag" :class="channelClass">{{ channelLabel }}</span>
                <template v-if="isRecallAction">
                  <span v-if="reranked" class="tag rr"><Sparkles :size="11" /> 已重排</span>
                  <span v-else class="tag plain">未重排</span>
                  <span v-if="rewriteApplied" class="tag rw"><Brain :size="11" /> 已改写</span>
                </template>
                <span v-if="log.status === 'denied'" class="tag red">已拒绝</span>
              </div>
            </div>
            <button class="ard-close" title="关闭（Esc）" @click="$emit('close')"><X :size="18" /></button>
          </header>

          <div class="ard-body">
            <!-- 加载中 -->
            <div v-if="loading" class="ard-skeleton">
              <div class="sk sk-row" v-for="n in 6" :key="n"></div>
            </div>

            <!-- 失败 -->
            <div v-else-if="error" class="ard-error">
              <AlertCircle :size="20" />
              <div>
                <b>{{ error }}</b>
                <p>可能是该记录已被清理，或当前账号无权查看。</p>
              </div>
              <button class="ghost" @click="fetchDetail">重试</button>
            </div>

            <template v-else-if="log">
              <AuditSummary />
              <AuditRewriteCard />
              <AuditRecallList />
            </template>
          </div>
        </aside>
      </div>
    </transition>

    <!-- 片段详情弹层（与问答/评测共用 RecallDetail） -->
    <RecallDetail
      v-if="detailItem"
      :item="detailItem"
      :rank="detailRank"
      :rerank="detailRerank"
      :meta="snapshotRerank"
      @close="detailItem = null"
    />
  </Teleport>
</template>

<script setup>
import { provide } from 'vue'
import { X, ScrollText, Sparkles, AlertCircle, Brain } from 'lucide-vue-next'
import RecallDetail from './RecallDetail.vue'
import AuditSummary from './audit/AuditSummary.vue'
import AuditRewriteCard from './audit/AuditRewriteCard.vue'
import AuditRecallList from './audit/AuditRecallList.vue'
import { AUDIT_KEY } from './audit/context'
import { useAuditDrawer } from './audit/useAuditDrawer'

const props = defineProps({
  logId: { type: [Number, String], default: null },
})
const emit = defineEmits(['close'])

const ctx = useAuditDrawer(props, emit)
provide(AUDIT_KEY, ctx)

const {
  loading, error, log, detailItem, detailRank, detailRerank,
  snapshotRerank, rewriteApplied, reranked, isRecallAction, channelLabel, channelClass, fetchDetail,
} = ctx
</script>

<style scoped>
.ard-mask {
  position: fixed; inset: 0; z-index: 700;
  background: rgba(18, 20, 34, .46);
  display: flex; justify-content: flex-end;
}
.ard-panel {
  width: min(720px, 96vw); height: 100%;
  background: #f6f7fb;
  box-shadow: -18px 0 60px rgba(18, 24, 48, .25);
  display: flex; flex-direction: column;
  overflow: hidden;
}
.ard-head {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 12px;
  padding: 18px 22px 14px;
  background: linear-gradient(135deg, #ffffff 0%, #f4f1ff 100%);
  border-bottom: 1px solid var(--line);
  flex-shrink: 0;
}
.ard-head-main { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.ard-kicker {
  display: inline-flex; align-items: center; gap: 6px;
  font-size: 12px; font-weight: 700; color: var(--primary); letter-spacing: .02em;
}
.ard-id { color: var(--muted); font-weight: 600; }
.ard-badges { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.ard-action {
  font-size: 12px; padding: 3px 9px; border-radius: 6px;
  background: #fff; border: 1px solid var(--line); color: var(--text-2);
}
.tag { display: inline-flex; align-items: center; gap: 4px; }
.tag.rr { background: #e0f5f0; color: #0e7a5f; }
.tag.rw { background: #f3e8ff; color: #7e22ce; }
.tag.plain { background: #eef0f6; color: #6b7390; }
.tag.green { background: #e6f7ee; color: #1a8a55; }
.tag.amber { background: #fff4e0; color: #b26b00; }
.tag.red { background: #ffecec; color: #c0392b; }
.ard-close {
  width: 34px; height: 34px; padding: 0; border-radius: 10px; border: 1px solid var(--line);
  background: #fff; color: var(--text-2); cursor: pointer; flex-shrink: 0;
  display: inline-flex; align-items: center; justify-content: center;
  transition: all .15s;
}
.ard-close:hover { color: var(--primary); border-color: var(--primary); background: var(--primary-soft); }

.ard-body {
  flex: 1; overflow-y: auto; padding: 16px 22px 28px;
  display: flex; flex-direction: column; gap: 14px;
}

/* 骨架屏 */
.ard-skeleton { display: flex; flex-direction: column; gap: 10px; }
.sk { height: 58px; border-radius: 12px; background: linear-gradient(90deg, #eceef5 25%, #f6f7fb 37%, #eceef5 63%); background-size: 400% 100%; animation: sh 1.3s ease infinite; }
.sk-row:first-child { height: 92px; }
@keyframes sh { 0% { background-position: 100% 50%; } 100% { background-position: 0 50%; } }

.ard-error {
  display: flex; align-items: flex-start; gap: 12px;
  background: #fff5f5; border: 1px solid #ffd0d0; border-radius: 13px; padding: 18px;
  color: #b42318;
}
.ard-error b { font-size: 13.5px; }
.ard-error p { margin: 4px 0 0; font-size: 12.5px; color: #8a3b3b; }
.ard-error button { margin-left: auto; flex-shrink: 0; }

/* 抽屉动画 */
.ard-enter-active, .ard-leave-active { transition: opacity .2s ease; }
.ard-enter-active .ard-panel, .ard-leave-active .ard-panel { transition: transform .24s cubic-bezier(.22,.8,.32,1); }
.ard-enter-from, .ard-leave-to { opacity: 0; }
.ard-enter-from .ard-panel, .ard-leave-to .ard-panel { transform: translateX(40px); }

@media (max-width: 640px) {
  .ard-panel { width: 100vw; }
  .ard-body { padding: 12px 14px 24px; }
  .ard-head { padding: 14px 14px 12px; }
}
</style>
