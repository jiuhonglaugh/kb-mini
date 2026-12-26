<template>
  <div class="fm" :class="{ bad: fb.rating === -1, compact }">
    <div class="fm-head">
      <b>{{ fb.rating === 1 ? '👍 有帮助' : '👎 没帮助' }}</b>
      <span v-if="fb.reason_labels && fb.reason_labels.length" class="fm-reason">原因：{{ fb.reason_labels.join('、') }}</span>
      <span v-if="fb.linked_case_id" class="tag green">已转用例 #{{ fb.linked_case_id }}</span>
      <span v-else-if="fb.handled" class="tag">已处理</span>
      <span v-else-if="fb.rating === -1" class="tag red">待处理</span>
      <router-link v-if="link" to="/feedback" class="fm-link">去反馈工作台 →</router-link>
    </div>
    <div v-if="fb.comment" class="fm-line">备注：{{ fb.comment }}</div>
    <div v-if="fb.rating === -1" class="fm-line">
      归因：{{ causeText(fb.cause) }}<template v-if="fb.updated_at"> · 更新于 {{ fb.updated_at }}</template>
    </div>
  </div>
</template>

<script setup>
/**
 * 反馈摘要块（评价 / 原因 / 处理状态 / 备注 / 归因）
 * 反馈工作台的「反馈详情」弹窗与历史记录的问答详情共用同一套展示，避免两处各写一份。
 */
defineProps({
  fb: { type: Object, required: true },
  // 是否显示「去反馈工作台 →」链接（历史记录页用）
  link: { type: Boolean, default: false },
  // 紧凑模式：放在弹窗内时去掉外边距
  compact: { type: Boolean, default: false },
})

function causeText(c) {
  return c === 'no_hit' ? '无命中' : c === 'low_score' ? '低于参考线' : '命中但答不好'
}
</script>

<style scoped>
.fm { margin-bottom: 12px; padding: 9px 12px; border-radius: 9px; font-size: 12.5px; line-height: 1.6; background: #f4fbf6; border: 1px solid #bfe8d0; color: #0f7a3d; }
.fm.compact { margin-bottom: 10px; }
.fm.bad { background: #fff6f6; border-color: #f6c9cb; color: #a12c31; }
.fm-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.fm-head .tag { font-size: 11px; }
.fm-reason { color: var(--text-2); }
.fm.bad .fm-reason { color: #8a4a4e; }
.fm-line { margin-top: 3px; font-size: 12px; color: var(--text-2); word-break: break-word; }
.fm-link { margin-left: auto; font-size: 12px; font-weight: 600; color: var(--primary); white-space: nowrap; }
</style>
