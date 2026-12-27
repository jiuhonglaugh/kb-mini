<template>
  <div>
    <div class="filters">
      <select v-model="filters.rating" @change="loadList(1)">
        <option value="-1">仅差评</option>
        <option value="1">仅好评</option>
        <option value="all">全部评价</option>
      </select>
      <select v-model="filters.handled" @change="loadList(1)">
        <option value="all">处理状态：全部</option>
        <option value="0">未处理</option>
        <option value="1">已处理</option>
      </select>
      <select v-model="filters.cause" @change="loadList(1)">
        <option value="all">归因：全部</option>
        <option value="no_hit">无命中</option>
        <option value="low_score">低于参考线</option>
        <option value="normal">命中但答不好</option>
      </select>
      <select v-model="filters.reason" @change="onReasonChange">
        <option value="">原因：全部</option>
        <option v-for="r in reasons" :key="r.code" :value="r.code">{{ r.label }}</option>
      </select>
      <button
        class="small review-btn" :class="{ on: filters.reason === 'out_of_scope' }"
        title="库外问题不计入差评率，但需要复核是否把库内问题误判成了库外"
        @click="openOutReview"
      >
        🕵 库外待复核
        <em v-if="summary?.out_of_scope">{{ summary.out_of_scope }}</em>
        <em v-if="summary?.out_of_scope_suspect" class="sus">疑似误判 {{ summary.out_of_scope_suspect }}</em>
      </button>
      <label v-if="filters.reason === 'out_of_scope'" class="chk">
        <input type="checkbox" :checked="filters.suspected === '1'" @change="toggleSuspected($event.target.checked)" />
        仅看疑似误判
      </label>
      <select v-model="filters.kb_id" @change="loadList(1)">
        <option value="">知识库：全部</option>
        <option v-for="k in kbs" :key="k.id" :value="String(k.id)">{{ k.name }}</option>
      </select>
      <input v-model="filters.keyword" class="kw-input" type="text" placeholder="🔍 搜索问题 / 备注" @keyup.enter="loadList(1)" />
      <button class="small ghost" @click="loadList(1)">查询</button>
    </div>

    <div v-if="!list.length" class="empty">
      <div class="emoji">📭</div>
      {{ loading ? '加载中…' : '没有符合条件的反馈' }}
    </div>
    <div v-else class="table-scroll">
      <table class="fb-table">
        <thead>
          <tr>
            <th style="width:96px">评价 / 来源</th>
            <th style="min-width:210px">问题 / 备注</th>
            <th>原因</th>
            <th>归因</th>
            <th>知识库</th>
            <th>召回</th>
            <th style="width:86px">状态</th>
            <th>时间</th>
            <th style="width:232px">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="f in list" :key="f.id" :class="{ 'row-done': f.handled }">
            <td>
              <span class="tag" :class="fbTag(f).cls">{{ fbTag(f).text }}</span>
              <div class="src" :class="'src-' + srcKind(f)">{{ sourceLabel(f) }}</div>
            </td>
            <td>
              <div class="q-text">{{ f.query }}</div>
              <div v-if="f.comment" class="cmt">备注：{{ f.comment }}</div>
            </td>
            <td>
              <template v-if="f.reason_labels && f.reason_labels.length">
                <span v-for="lb in f.reason_labels" :key="lb" class="tag amber reason-tag">{{ lb }}</span>
              </template>
              <span v-else class="muted">—</span>
              <div v-if="f.suspected" :title="f.suspect_reason">
                <span class="tag red reason-tag suspect-tag">疑似误判</span>
              </div>
            </td>
            <td>
              <span v-if="f.rating === -1 && f.cause" class="tag" :class="causeClass(f.cause)">{{ causeLabel(f.cause) }}</span>
              <span v-else class="muted">—</span>
            </td>
            <td>
              <router-link v-if="f.kb_can_open" :to="'/kb/' + f.kb_id" class="kb-link">{{ f.kb_name }}</router-link>
              <span v-else :title="f.kb_hint">{{ f.kb_name }}</span>
            </td>
            <td class="num">
              <span :class="{ low: f.hit && f.top_score < f.low_line }">{{ f.hit ? fmtScore(f.top_score) : '未命中' }}</span>
              <div class="sub-line">{{ f.rerank ? '精排分' : '融合分' }}<template v-if="f.hit"> · 线 {{ f.low_line }}</template></div>
            </td>
            <td>
              <span v-if="f.linked_case_id" class="tag green" :title="'已转为评测用例 #' + f.linked_case_id">已转用例</span>
              <span v-else-if="f.handled" class="tag">已处理</span>
              <span v-else-if="f.rating === -1 && !isOutOfScope(f)" class="tag red">未处理</span>
              <span v-else class="muted">—</span>
            </td>
            <td class="time">
              {{ fmtTime(f.created_at) }}
              <div v-if="f.username" class="sub-line">{{ f.username }}</div>
            </td>
            <td class="ops">
              <button class="ghost tiny" @click="openFbDetail(f)">详情</button>
              <button class="ghost tiny" title="用这个问题创建一条评测用例" @click="openConv(f)">转用例</button>
              <button class="ghost tiny" title="人工改判评分/原因（如把误判为库外的问题改回 not_found）" @click="openReclassify(f)">改判</button>
              <button class="ghost tiny" @click="toggleHandled(f)">{{ f.handled ? '恢复' : '标记处理' }}</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="total > pageSize" class="pager">
      <button :disabled="page <= 1" @click="loadList(page - 1)">‹ 上一页</button>
      <span class="muted">第 {{ page }} / {{ totalPages }} 页 · 共 {{ total }} 条</span>
      <button :disabled="page >= totalPages" @click="loadList(page + 1)">下一页 ›</button>
    </div>
  </div>
</template>

<script setup>
import { useFb } from './context'
import { srcKind, sourceLabel, causeLabel, causeClass, fbTag, isOutOfScope } from './helpers'
import { score as fmtScore, time as fmtTime } from '../../utils/format'

const {
  filters, list, total, page, pageSize, totalPages, loading, reasons, kbs, summary,
  loadList, openFbDetail, openConv, toggleHandled, openReclassify,
  openOutReview, toggleSuspected, onReasonChange,
} = useFb()
</script>

<style scoped>
/* 筛选 */
.filters { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
.filters select { padding: 6px 8px; font-size: 12.5px; border: 1px solid var(--line); border-radius: 8px; background: #fff; color: var(--text); max-width: 190px; }
.review-btn { display: inline-flex; align-items: center; gap: 5px; }
.review-btn.on { background: var(--primary-soft); border-color: var(--primary); color: var(--primary); font-weight: 600; }
.review-btn em { font-style: normal; font-size: 11px; font-weight: 700; background: var(--line-soft); color: var(--text-2); border-radius: 9px; padding: 0 6px; }
.review-btn em.sus { background: var(--danger-soft); color: var(--danger); }
.chk { display: inline-flex; align-items: center; gap: 5px; font-size: 12.5px; color: var(--text-2); cursor: pointer; }
.chk input { margin: 0; }
.suspect-tag { margin-top: 2px; }
.kw-input { padding: 6px 10px; font-size: 12.5px; min-width: 170px; max-width: 240px; border: 1px solid var(--line); border-radius: 8px; }

/* 表格 */
.fb-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.fb-table th { text-align: left; padding: 9px 10px; background: var(--line-soft); color: var(--text-2); font-weight: 600; font-size: 12px; white-space: nowrap; }
.fb-table td { padding: 10px; border-bottom: 1px solid var(--line-soft); vertical-align: top; }
.fb-table td.num { font-variant-numeric: tabular-nums; white-space: nowrap; }
.fb-table td.time { white-space: nowrap; font-size: 12px; color: var(--text-2); }
.fb-table tr.row-done td { opacity: .72; }
.fb-table .low { color: var(--danger); font-weight: 650; }
.sub-line { font-size: 11px; color: var(--muted); margin-top: 2px; font-weight: 400; }
.q-text { font-weight: 550; color: var(--text); line-height: 1.5; word-break: break-word; }
.cmt { font-size: 12px; color: var(--text-2); margin-top: 4px; line-height: 1.5; word-break: break-word; }
.reason-tag { margin: 0 4px 4px 0; display: inline-block; font-size: 11px; padding: 1px 7px; }
.src { font-size: 11px; margin-top: 5px; display: inline-block; padding: 1px 6px; border-radius: 6px; white-space: nowrap; }
.src-web { background: var(--primary-soft); color: var(--primary); }
.src-mcp { background: #fef3e2; color: var(--warn); }
.src-rest { background: #e6f6fa; color: #0891b2; }
.kb-link { color: var(--primary); font-weight: 600; }
.kb-link:hover { text-decoration: underline; }
.ops { white-space: nowrap; }
.ops button { margin: 0 3px 4px 0; }
button.tiny { padding: 3px 8px; font-size: 12px; border-radius: 6px; }

.pager { display: flex; align-items: center; justify-content: center; gap: 14px; margin-top: 14px; }
.pager button { padding: 5px 12px; font-size: 12px; }
</style>
