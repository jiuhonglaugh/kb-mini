<template>
  <!-- 反馈详情弹窗 -->
  <div v-if="detailFb" class="modal-mask" @click.self="detailFb = null">
    <div class="modal">
      <h3>反馈详情</h3>
      <FeedbackMeta :fb="detailFb" compact />
      <div class="d-rows">
        <div class="d-row"><span>问题</span><b>{{ detailFb.query }}</b></div>
        <div class="d-row"><span>来源</span><b>{{ sourceLabel(detailFb) }}<template v-if="detailFb.username"> · {{ detailFb.username }}</template></b></div>
        <div class="d-row"><span>知识库</span><b>{{ detailFb.kb_name }}</b></div>
        <div class="d-row"><span>召回</span><b>{{ recallText(detailFb) }}</b></div>
        <div v-if="detailFb.doc_names" class="d-row"><span>命中片段来自</span><b>{{ detailFb.doc_names }}</b></div>
        <div class="d-row"><span>时间</span><b>{{ fmtTime(detailFb.created_at) }}</b></div>
      </div>
      <div class="row modal-foot">
        <button v-if="detailFb.qa_id" class="primary" @click="gotoHistory(detailFb)">在历史记录中打开</button>
        <button class="secondary" @click="detailFb = null">关闭</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import FeedbackMeta from '../../components/FeedbackMeta.vue'
import { useFb } from './context'
import { sourceLabel, recallText } from './helpers'
import { time as fmtTime } from '../../utils/format'

const { detailFb, gotoHistory } = useFb()
</script>

<style scoped>
.d-rows { display: flex; flex-direction: column; gap: 9px; }
.d-row { display: grid; grid-template-columns: 96px minmax(0, 1fr); gap: 10px; font-size: 13px; line-height: 1.6; }
.d-row span { color: var(--muted); }
.d-row b { font-weight: 550; color: var(--text); word-break: break-word; }
.modal-foot { justify-content: flex-end; margin-top: 16px; }
</style>
