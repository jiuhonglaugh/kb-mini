<template>
  <div class="history-page">
    <div class="history-columns">
      <!-- 左栏：合并时间线 -->
      <div class="col-left">
        <div class="card timeline-card">
          <div class="section-title">
            <h3>🕘 历史记录</h3>
            <div class="row" style="gap:8px">
              <button class="ghost" :class="{ on: filter === 'all' }" @click="filter = 'all'">全部</button>
              <button class="ghost" :class="{ on: filter === 'test' }" @click="filter = 'test'">召回</button>
              <button class="ghost" :class="{ on: filter === 'qa' }" @click="filter = 'qa'">问答</button>
              <button class="ghost" @click="loadAll">刷新</button>
            </div>
          </div>

          <div class="toolbar">
            <input v-model="keyword" class="search-input" type="text" placeholder="🔍 搜索问题名称…" />
            <label class="select-all" title="选中当前页全部记录">
              <input type="checkbox" :checked="allPageSelected" :indeterminate.prop="somePageSelected" @change="toggleSelectAllPage" />
              <span>本页全选</span>
            </label>
            <span v-if="selected.size" class="muted sel-count">已选 {{ selected.size }}</span>
            <button v-if="selected.size" class="danger" @click="removeSelected">删除选中（{{ selected.size }}）</button>
            <button v-if="selected.size" class="ghost" @click="selected.clear()">取消选择</button>
          </div>

          <div class="timeline-scroll">
            <div
              v-for="rec in paged"
              :key="rec.type + rec.id"
              class="hist-row"
              :class="{ active: detail && detail.type === rec.type && detail.id === rec.id, selected: selected.has(rec.type + ':' + rec.id) }"
              @click="openDetail(rec)"
            >
              <div class="row">
                <input
                  type="checkbox"
                  class="row-check"
                  :checked="selected.has(rec.type + ':' + rec.id)"
                  @click.stop
                  @change="toggleSelect(rec)"
                />
                <span class="tag" :class="rec.type === 'qa' ? 'green' : ''">{{ rec.type === 'qa' ? '问答' : '召回' }}</span>
                <span v-if="rec.rerank" class="tag rr" :title="'本次检索经过重排序' + (rec.rerank_model ? '：' + rec.rerank_model : '')">已重排</span>
                <span v-if="rec.type === 'qa' && rec.fb_unhandled" class="tag red" title="这条问答被标记为没帮助，还没处理">未处理差评</span>
                <span v-else-if="rec.type === 'qa' && rec.fb_rating === -1" class="tag" title="这条问答的差评已处理">差评已处理</span>
                <span v-else-if="rec.type === 'qa' && rec.fb_rating === 1" class="tag green" title="这条问答被标记为有帮助">有帮助</span>
                <b>{{ rec.query }}</b>
                <div class="spacer"></div>
                <span class="muted time">{{ fmtTime(rec.created_at) }}</span>
              </div>
              <div class="hint preview-line">{{ rec.preview }}</div>
              <button class="danger del" @click.stop="remove(rec)">删除</button>
            </div>
            <div v-if="!filtered.length" class="empty" style="padding:30px">{{ keyword ? '没有匹配的记录' : '暂无历史记录' }}</div>
          </div>

          <div v-if="filtered.length > pageSize" class="pager-mini">
            <button :disabled="page <= 1" @click="page--">‹ 上一页</button>
            <span class="muted">第 {{ page }} / {{ totalPages }} 页</span>
            <button :disabled="page >= totalPages" @click="page++">下一页 ›</button>
          </div>
        </div>
      </div>

      <!-- 右栏：详情预览 -->
      <div class="col-right">
        <div class="card detail-card">
          <div class="section-title">
            <h3>🖥 {{ detail ? (detail.type === 'qa' ? '问答详情' : '召回详情') : '详情预览' }}</h3>
            <button v-if="detail" class="secondary" @click="detail = null">关闭</button>
          </div>
          <div v-if="!detail" class="empty empty-center"><div class="emoji">📋</div>点击左侧一条记录查看详情</div>
          <div v-else-if="detailLoading" class="empty empty-center"><div class="emoji">⏳</div>加载中…</div>
          <div v-else class="detail-scroll">
            <div class="detail-query"><span class="muted">问题：</span>{{ detail.query }}</div>
            <FeedbackMeta v-if="detail.feedback" :fb="detail.feedback" link />
            <FeedbackBar
              v-if="detail.type === 'qa'"
              :qa-id="detail.id"
              :feedback="detail.feedback"
              :show-summary="false"
              @change="onFeedbackChange"
            />
            <div v-if="detail.rerank" class="rr-line">
              ✨ 已重排序<template v-if="detail.rerank_model"> · {{ detail.rerank_model }}</template>
              <span class="muted">（来源为精排顺序；主分数为归一化精排分，附粗排分对比）</span>
            </div>
            <div v-if="detail.answer" class="answer-box"><div style="white-space:pre-wrap">{{ detail.answer }}</div></div>
            <CitedImages v-if="detail.answer" :items="detail.items" :answer="detail.answer" class="hist-cited-imgs" />
            <h4 v-if="detail.items && detail.items.length" class="result-head">
              📎 来源（{{ detail.items.length }}）
              <span class="click-hint">点击结果查看片段全文与重排前后分数</span>
            </h4>
            <div
              v-for="(it, i) in detail.items"
              :key="i"
              class="result clickable"
              role="button"
              tabindex="0"
              title="点击查看片段全文、重排前后分数与排名"
              @click="openDetailItem(it, i)"
              @keyup.enter="openDetailItem(it, i)"
            >
              <div class="row">
                <b>[{{ i+1 }}] <span v-if="it.kb_name" class="tag kb-tag">{{ it.kb_name }}</span> {{ it.filename }} · 第{{ it.chunk_index+1 }}块</b>
                <span v-if="it.img_key" class="tag img-tag">🖼 图片块</span>
                <span class="tag" :title="detail.rerank ? '归一化精排分（排序与低分线口径）' : '召回分（向量 / 融合分）'">
                  {{ detail.rerank ? '精排 ' : '召回 ' }}{{ fmtScore(it.score) }}
                </span>
                <span v-if="it.recall_score != null" class="tag score-recall" title="重排前粗排分（向量 / 融合分）">粗排 {{ fmtScore(it.recall_score) }}</span>
                <span v-if="detail.rerank && it.rerank_score != null" class="tag score-raw" title="重排模型原始输出分">原始 {{ fmtScore(it.rerank_score) }}</span>
                <div class="spacer"></div>
                <button class="ghost" @click.stop="openDetailItem(it, i)">🧾 片段与分数</button>
                <button class="ghost" @click.stop="locate(it)">📍 定位原文</button>
              </div>
              <ChunkImage v-if="it.img_key" :doc-id="it.doc_id" :img-key="it.img_key"
                          :alt="`${it.filename || '文档'} · 第${(it.chunk_index || 0) + 1}块（图片块）`" />
              <pre>{{ it.content }}</pre>
            </div>
            <div v-if="!detail.items || !detail.items.length" class="empty" style="padding:20px">无来源记录</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 召回片段详情 -->
    <RecallDetail
      v-if="detailItem"
      :item="detailItem"
      :rank="detailRank"
      :rerank="detailRerank"
      :locatable="true"
      @close="detailItem = null"
      @locate="onDetailLocate"
    />

    <!-- 源文档预览弹层 -->
    <transition name="modal">
      <div v-if="previewDoc" class="modal-mask" @click.self="previewDoc=null">
        <div class="modal preview-modal">
          <div class="modal-head"><h3>源文档 · {{ previewDoc.filename }}</h3><button class="secondary" @click="previewDoc=null">关闭</button></div>
          <SourcePreview :doc="previewDoc" :focus="previewFocus" :page-size="200" />
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup>
import { ref, computed, watch, onActivated } from 'vue'
import { useRoute } from 'vue-router'
import { get, del, toast, askConfirm } from '../api'
import SourcePreview from '../components/SourcePreview.vue'
import RecallDetail from '../components/RecallDetail.vue'
import ChunkImage from '../components/ChunkImage.vue'
import CitedImages from '../components/CitedImages.vue'
import FeedbackBar from '../components/FeedbackBar.vue'
import FeedbackMeta from '../components/FeedbackMeta.vue'
import { score, time as fmtTime } from '../utils/format'

const fmtScore = (v) => score(v, 4)

const route = useRoute()
let directOpened = false

const all = ref([])
const filter = ref('all')
const keyword = ref('')
const page = ref(1)
const pageSize = 10
const selected = ref(new Set())

const detail = ref(null)
const detailLoading = ref(false)
const previewDoc = ref(null)
const previewFocus = ref(null)
const detailItem = ref(null)
const detailRank = ref(1)
const detailRerank = ref(false)

function openDetailItem(it, idx) {
  detailItem.value = it
  detailRank.value = idx + 1
  detailRerank.value = !!detail.value?.rerank
}
function onDetailLocate(it) {
  detailItem.value = null
  locate(it)
}

// 反馈提交 / 修改 / 撤回后：同步详情与左侧时间线徽标
function onFeedbackChange(fb) {
  if (detail.value) detail.value.feedback = fb || null
  const rec = all.value.find(r => r.type === 'qa' && detail.value && r.id === detail.value.id)
  if (rec) {
    rec.fb_rating = fb ? fb.rating : 0
    rec.fb_unhandled = !!fb && fb.rating === -1 && !fb.handled
  }
}

watch([keyword, filter], () => { page.value = 1 })

onActivated(loadAll)

async function loadAll() {
  const [t, q] = await Promise.all([
    get('/api/kbs/0/tests', { params: { page: 1, page_size: 200 } }),
    get('/api/kbs/0/qa-history', { params: { page: 1, page_size: 200 } }),
  ])
  const tests = (t.items || []).map(x => ({
    type: 'test', id: x.id, query: x.query, created_at: x.created_at,
    preview: x.results_preview, rerank: Number(x.rerank || 0) === 1, rerank_model: x.rerank_model || '',
  }))
  const qas = (q.items || []).map(x => ({
    type: 'qa', id: x.id, query: x.query, created_at: x.created_at,
    preview: x.answer, rerank: Number(x.rerank || 0) === 1, rerank_model: x.rerank_model || '',
    fb_rating: Number(x.feedback_rating || 0), fb_unhandled: !!x.feedback_unhandled,
  }))
  // 统一按创建时间倒序（时间格式一致 YYYY-MM-DD HH:MM:SS，可直接字符串比较）
  all.value = [...tests, ...qas].sort((a, b) => (b.created_at || '').localeCompare(a.created_at || ''))
  page.value = 1
  selected.value = new Set()

  // 直达：/history?qa=ID（从反馈工作台「在历史记录中打开」或概览最近差评进入）只执行一次
  if (!directOpened) {
    directOpened = true
    const wantQa = Number(route.query.qa || 0)
    if (wantQa) {
      const hit = all.value.find(r => r.type === 'qa' && r.id === wantQa)
      if (hit) {
        await openDetail(hit)
      } else {
        // 不在当前时间线（超过 200 条或已删除）：仍按 ID 直接拉详情，失败由 api 层提示
        try { await openDetail({ type: 'qa', id: wantQa, query: '' }) } catch { /* ignore */ }
      }
    }
  }
}

const filtered = computed(() => {
  let list = filter.value === 'all' ? all.value : all.value.filter(r => r.type === filter.value)
  const kw = keyword.value.trim().toLowerCase()
  if (kw) list = list.filter(r => (r.query || '').toLowerCase().includes(kw))
  return list
})
const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize)))
const paged = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize))

function recKey(rec) { return rec.type + ':' + rec.id }
function toggleSelect(rec) {
  const key = recKey(rec)
  const next = new Set(selected.value)
  next.has(key) ? next.delete(key) : next.add(key)
  selected.value = next
}
const allPageSelected = computed(() => paged.value.length > 0 && paged.value.every(r => selected.value.has(recKey(r))))
const somePageSelected = computed(() => paged.value.some(r => selected.value.has(recKey(r))) && !allPageSelected.value)
function toggleSelectAllPage() {
  const next = new Set(selected.value)
  if (allPageSelected.value) {
    paged.value.forEach(r => next.delete(recKey(r)))
  } else {
    paged.value.forEach(r => next.add(recKey(r)))
  }
  selected.value = next
}

async function openDetail(rec) {
  detailItem.value = null
  detail.value = { type: rec.type, id: rec.id, query: rec.query, items: [], answer: '', rerank: false, rerank_model: '', feedback: null }
  detailLoading.value = true
  try {
    if (rec.type === 'qa') {
      const d = await get(`/api/qa-history/${rec.id}`)
      const srcs = d.sources || []
      // 旧记录没有 rerank 列值时，按来源是否带 rerank_score 推断
      const rr = Number(d.rerank || 0) === 1 || srcs.some(s => s.rerank_score != null)
      detail.value = {
        type: 'qa', id: rec.id, query: d.query, answer: d.answer, items: srcs,
        rerank: rr, rerank_model: d.rerank_model || '',
        feedback: d.feedback || null,
      }
    } else {
      const d = await get(`/api/tests/${rec.id}`)
      const items = d.results || []
      const rr = Number(d.rerank || 0) === 1 || items.some(s => s.rerank_score != null)
      detail.value = {
        type: 'test', id: rec.id, query: d.query, answer: '', items,
        rerank: rr, rerank_model: d.rerank_model || '',
        feedback: null,
      }
    }
  } catch (e) { /* 失败原因已由 api 层统一提示（含标题） */ }
  finally { detailLoading.value = false }
}

async function remove(rec) {
  if (!await askConfirm('删除这条历史记录？此操作不可恢复。', '删除记录')) return
  await del(rec.type === 'qa' ? `/api/qa-history/${rec.id}` : `/api/tests/${rec.id}`)
  if (detail.value && detail.value.type === rec.type && detail.value.id === rec.id) detail.value = null
  await loadAll()
  toast('已删除', 'success')
}

async function removeSelected() {
  const n = selected.value.size
  if (!n) return
  if (!await askConfirm(`删除选中的 ${n} 条历史记录？此操作不可恢复。`, '批量删除记录')) return
  const targets = all.value.filter(r => selected.value.has(recKey(r)))
  try {
    for (const r of targets) {
      await del(r.type === 'qa' ? `/api/qa-history/${r.id}` : `/api/tests/${r.id}`)
    }
    if (detail.value && selected.value.has(recKey(detail.value))) detail.value = null
    toast(`已删除 ${targets.length} 条记录`, 'success')
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally {
    await loadAll()
  }
}

function locate(it) {
  previewDoc.value = { id: it.doc_id, filename: it.filename }
  previewFocus.value = {
    char_start: it.char_start ?? -1, char_end: it.char_end ?? -1,
    page: it.page ?? 0, heading_path: it.heading_path || '', active: true,
    content: it.content || '',   // 快照正文：原文档已删除/重建时兜底展示
  }
}
</script>

<style scoped>
.history-page { height: 100%; min-height: 0; }
.history-columns { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 18px; height: 100%; min-height: 0; }
.col-left, .col-right { min-width: 0; min-height: 0; display: flex; flex-direction: column; }
.section-title { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; flex-shrink: 0; }
.section-title h3 { font-size: 16px; }
.ghost.on { background: var(--primary-soft); color: var(--primary); }

.timeline-card, .detail-card { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.timeline-scroll, .detail-scroll { flex: 1; min-height: 0; overflow-y: auto; padding-right: 4px; }
.empty-center { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; }

.toolbar { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; flex-shrink: 0; flex-wrap: wrap; }
.search-input { flex: 1; min-width: 160px; max-width: 320px; padding: 7px 11px; font-size: 13px; }
.select-all { display: flex; align-items: center; gap: 5px; font-size: 12px; color: var(--text-2); cursor: pointer; white-space: nowrap; }
.select-all input, .row-check { width: 15px; height: 15px; cursor: pointer; margin: 0; accent-color: var(--primary); flex-shrink: 0; }
.sel-count { font-size: 12px; margin-left: auto; }
.toolbar button { font-size: 12px; padding: 6px 11px; }

.hist-row { position: relative; padding: 11px 12px; border: 1px solid var(--line-soft); border-radius: 9px; margin-bottom: 8px; cursor: pointer; transition: all .15s; }
.hist-row:hover { background: var(--primary-soft); border-color: var(--primary-2); }
.hist-row.active { background: var(--primary-soft); border-color: var(--primary); }
.hist-row.selected { background: #fff7ed; border-color: #f59e0b; }
.hist-row b { font-size: 13px; }
.hist-row .time { font-size: 11px; white-space: nowrap; }
.preview-line { max-width: 90%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.del { padding: 3px 9px; font-size: 11px; margin-top: 6px; }
.tag.green { background: #e9f9f0; color: var(--ok); }
.kb-tag { background: #f0eaff; color: #7048c8; }
.img-tag { background: #e8f4ff; color: #1d6fb8; }
.hist-row .tag.rr { font-size: 10px; padding: 1px 6px; border-radius: 9px; }
.tag.rr { background: #e0f5f0; color: #0e7a5f; }
.score-recall { background: #f2f3f8; color: #5b6478; }
.rr-line { margin-bottom: 12px; padding: 8px 11px; border-radius: 9px; font-size: 12px; line-height: 1.55; background: #eefbf6; border: 1px solid #b8ecd8; color: #0e7a5f; }
.rr-line .muted { color: #5f8e82; }

.pager-mini { display: flex; align-items: center; justify-content: center; gap: 14px; margin-top: 12px; flex-shrink: 0; }
.pager-mini button { padding: 5px 12px; font-size: 12px; }

.detail-query { padding: 12px 14px; background: var(--line-soft); border-radius: 9px; margin-bottom: 12px; font-size: 14px; }
.hist-cited-imgs { margin: -4px 0 14px; }
.answer-box { margin-bottom: 12px; padding: 14px; background: linear-gradient(135deg,#f5f7ff,#faf5ff); border: 1px solid var(--line); border-radius: 12px; }
.result-head { font-size: 14px; margin-bottom: 4px; }
.result { padding: 10px 0; border-bottom: 1px solid var(--line-soft); }
.result.clickable { cursor: pointer; padding: 10px 8px; margin: 0 -8px; border-radius: 9px; transition: background .15s; }
.result.clickable:hover, .result.clickable:focus-visible { background: var(--primary-soft); outline: none; }
.click-hint { font-size: 11px; font-weight: 400; color: var(--muted); margin-left: 8px; }
.result-head { display: flex; align-items: baseline; flex-wrap: wrap; }
.result pre { margin-top: 6px; max-height: 130px; }
.score-raw { background: #f5f7ff; color: #4a5aa8; }

.modal-mask { position: fixed; inset: 0; background: rgba(20,22,35,.5); display: flex; align-items: center; justify-content: center; z-index: 60; }
.modal { background: #fff; border-radius: 14px; padding: 22px; width: min(900px, 94vw); max-height: 90vh; overflow: auto; }
/* 预览弹层：全局 .modal 的 max-width:560px 会把这里卡成窄栏，显式覆盖成宽版 */
.preview-modal { padding: 20px; width: min(960px, 94vw); max-width: 94vw; }
.modal-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
@media (max-width: 1100px) { .history-columns { grid-template-columns: 1fr; height: auto; } }
</style>
