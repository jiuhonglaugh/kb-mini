<template>
  <div class="fb-bar">
    <!-- 已反馈摘要（测试问答页用；历史详情页已有只读块，可关掉避免重复） -->
    <div v-if="current && showSummary" class="fb-sum" :class="{ bad: current.rating === -1 }">
      <b>{{ current.rating === 1 ? '👍 有帮助' : '👎 没帮助' }}</b>
      <span v-if="current.reason_labels && current.reason_labels.length" class="fb-reason">原因：{{ current.reason_labels.join('、') }}</span>
      <span v-if="current.comment" class="fb-comment">备注：{{ current.comment }}</span>
    </div>

    <!-- 操作行 -->
    <div v-if="!picking" class="fb-actions">
      <template v-if="current">
        <span class="fb-done">已反馈</span>
        <button class="fb-btn" :class="{ on: current.rating === 1 }" :disabled="busy" @click="chooseUp">👍 有帮助</button>
        <button class="fb-btn bad" :class="{ on: current.rating === -1 }" :disabled="busy" @click="chooseDown">👎 没帮助</button>
        <button class="fb-btn link" :disabled="busy" @click="retract">撤回</button>
      </template>
      <template v-else>
        <span class="fb-ask">这次回答有帮助吗？</span>
        <button class="fb-btn" :disabled="busy" @click="chooseUp">👍 有帮助</button>
        <button class="fb-btn bad" :disabled="busy" @click="chooseDown">👎 没帮助</button>
      </template>
    </div>

    <!-- 👎 原因选择 -->
    <div v-else class="fb-pick">
      <div class="fb-pick-title">哪里没帮上？（可多选）</div>
      <div class="fb-chips">
        <button
          v-for="r in reasons"
          :key="r.code"
          class="fb-chip"
          :class="{ on: picked.includes(r.code) }"
          type="button"
          @click="toggle(r.code)"
        >{{ r.label }}</button>
      </div>
      <div class="fb-note-row">
        <input v-model="comment" maxlength="500" placeholder="补充说明（选填，最多 500 字）" @keyup.enter="submitDown" />
      </div>
      <div class="fb-pick-actions">
        <button class="primary small" :disabled="busy" @click="submitDown">{{ busy ? '提交中…' : '提交反馈' }}</button>
        <button class="ghost small" :disabled="busy" @click="picking = false">取消</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, onMounted } from 'vue'
import { get, post, del, toast } from '../api'

const props = defineProps({
  qaId: { type: Number, required: true },
  feedback: { type: Object, default: null },
  // 是否在组件内展示已反馈摘要（历史详情页已有只读块，可关掉）
  showSummary: { type: Boolean, default: true },
})
const emit = defineEmits(['change'])

// 原因标签字典：全站拉一次缓存复用
let reasonsCache = null
const reasons = ref([])
const current = ref(props.feedback || null)
const picking = ref(false)
const picked = ref([])
const comment = ref('')
const busy = ref(false)

watch(() => props.feedback, (v) => { current.value = v || null })
watch(() => props.qaId, () => {
  current.value = props.feedback || null
  picking.value = false
  picked.value = []
  comment.value = ''
})

onMounted(async () => {
  if (reasonsCache) { reasons.value = reasonsCache; return }
  try {
    const d = await get('/api/feedback/reasons')
    reasonsCache = d.items || []
    reasons.value = reasonsCache
  } catch { reasons.value = [] }
})

function toggle(code) {
  const i = picked.value.indexOf(code)
  if (i === -1) picked.value = [...picked.value, code]
  else picked.value = picked.value.filter(c => c !== code)
}

function chooseUp() {
  if (busy.value) return
  submit({ rating: 1 })
}

function chooseDown() {
  if (busy.value) return
  const same = current.value && current.value.rating === -1
  picked.value = same ? [...(current.value.reason || [])] : []
  comment.value = same ? (current.value.comment || '') : ''
  picking.value = true
}

async function submit(payload) {
  busy.value = true
  try {
    const r = await post(`/api/qa-history/${props.qaId}/feedback`, payload)
    current.value = r.feedback || null
    picking.value = false
    emit('change', current.value)
    toast(payload.rating === 1 ? '已记录：这条回答有帮助' : '已记录差评，可在「反馈与调优」查看处理进度', 'success')
  } catch (e) { /* 失败原因 api 层已统一提示 */ } finally { busy.value = false }
}

async function submitDown() {
  if (!picked.value.length) { toast('请至少选择一个原因', 'error'); return }
  await submit({ rating: -1, reason: picked.value, comment: comment.value })
}

async function retract() {
  if (busy.value) return
  busy.value = true
  try {
    await del(`/api/qa-history/${props.qaId}/feedback`)
    current.value = null
    emit('change', null)
    toast('已撤回反馈', 'success')
  } catch (e) { /* 失败原因 api 层已统一提示 */ } finally { busy.value = false }
}
</script>

<style scoped>
.fb-bar { margin: 8px 0 2px; }
.fb-sum { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; font-size: 12.5px; line-height: 1.7; padding: 8px 11px; border-radius: 9px; margin-bottom: 8px; background: var(--ok-soft); border: 1px solid #bfe8d0; color: #0f7a3d; }
.fb-sum.bad { background: var(--danger-soft); border-color: #f6c9cb; color: #a12c31; }
.fb-reason { color: var(--text-2); }
.fb-comment { color: var(--text-2); word-break: break-word; }
.fb-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.fb-ask { font-size: 12.5px; color: var(--muted); }
.fb-done { font-size: 12px; color: var(--muted); }
.fb-btn { font-size: 12.5px; padding: 5px 11px; border-radius: 8px; border: 1px solid var(--line); background: #fff; color: var(--text-2); cursor: pointer; transition: all .15s; }
.fb-btn:hover:not(:disabled) { border-color: var(--primary-2); color: var(--primary); }
.fb-btn.on:not(.bad) { border-color: #9fd9b8; background: var(--ok-soft); color: #0f7a3d; font-weight: 600; }
.fb-btn.bad:hover:not(:disabled), .fb-btn.bad.on { border-color: #f0a9ac; color: #a12c31; }
.fb-btn.bad.on { background: var(--danger-soft); font-weight: 600; }
.fb-btn.link { border-color: transparent; background: transparent; color: var(--muted); }
.fb-btn.link:hover:not(:disabled) { color: var(--danger); border-color: transparent; }
.fb-pick { border: 1px solid var(--line); border-radius: var(--radius-sm); padding: 10px 12px; background: #fbfcff; }
.fb-pick-title { font-size: 12.5px; color: var(--text-2); margin-bottom: 8px; }
.fb-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.fb-chip { font-size: 12px; padding: 4px 10px; border-radius: 14px; border: 1px solid var(--line); background: #fff; color: var(--text-2); cursor: pointer; transition: all .15s; }
.fb-chip:hover { border-color: var(--primary-2); color: var(--primary); }
.fb-chip.on { border-color: var(--primary); background: var(--primary-soft); color: var(--primary); font-weight: 600; }
.fb-note-row { margin-top: 8px; }
.fb-note-row input { width: 100%; padding: 6px 10px; font-size: 12.5px; border: 1px solid var(--line); border-radius: 8px; outline: none; }
.fb-note-row input:focus { border-color: var(--primary-2); }
.fb-pick-actions { display: flex; gap: 8px; margin-top: 8px; }
</style>
