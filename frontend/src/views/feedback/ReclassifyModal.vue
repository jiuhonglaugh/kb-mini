<template>
  <!-- 人工改判弹窗 -->
  <div v-if="rc.open" class="modal-mask" @click.self="closeReclassify">
    <div class="modal">
      <h3>改判反馈</h3>
      <div class="rc-q"><span class="muted">问题：</span>{{ rc.fb?.query }}</div>
      <div class="field">
        <label>评价</label>
        <div class="rc-seg">
          <button :class="{ on: rc.rating === -1 }" @click="rc.rating = -1">👎 差评（召回缺陷）</button>
          <button :class="{ on: rc.rating === 1 }" @click="rc.rating = 1">👍 好评（检索有用）</button>
        </div>
      </div>
      <div v-if="rc.rating === -1" class="field">
        <label>差评原因（可多选）</label>
        <div class="rc-reasons">
          <button
            v-for="r in reasons" :key="r.code" class="rc-chip"
            :class="{ on: rc.reason.includes(r.code) }"
            @click="toggleRcReason(r.code)"
          >{{ r.label }}</button>
        </div>
      </div>
      <div class="field">
        <label>备注（可选）</label>
        <input v-model="rc.comment" placeholder="改判说明，如：库内有相关文档但未召回" />
      </div>
      <div class="hint" style="margin-top:-4px">改判为真实差评后会重置为待处理，重新进入差评工作台与调参统计；仅标为 out_of_scope 的不计入差评。</div>
      <div class="row modal-foot">
        <button class="secondary" @click="closeReclassify">取消</button>
        <button class="primary" :disabled="!canReclassify || rc.saving" @click="doReclassify">{{ rc.saving ? '提交中…' : '保存改判' }}</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useFb } from './context'

const { rc, reasons, canReclassify, closeReclassify, toggleRcReason, doReclassify } = useFb()
</script>

<style scoped>
.field { margin-bottom: 14px; }
.field label { display: block; margin-bottom: 6px; font-size: 13px; color: var(--text-2); }
.field input { width: 100%; }
.rc-q { padding: 10px 12px; background: var(--line-soft); border-radius: 9px; font-size: 13.5px; margin-bottom: 14px; word-break: break-word; }
.rc-seg { display: flex; gap: 8px; }
.rc-seg button { flex: 1; border: 1px solid var(--line); background: #fff; border-radius: 9px; padding: 8px 10px; font-size: 13px; color: var(--text-2); }
.rc-seg button.on { border-color: var(--primary); background: var(--primary-soft); color: var(--primary); font-weight: 600; }
.rc-reasons { display: flex; flex-wrap: wrap; gap: 6px; }
.rc-chip { border: 1px solid var(--line); background: #fff; border-radius: 14px; padding: 4px 11px; font-size: 12.5px; color: var(--text-2); }
.rc-chip.on { border-color: var(--primary); background: var(--primary-soft); color: var(--primary); font-weight: 600; }
.modal-foot { justify-content: flex-end; margin-top: 16px; }
</style>
