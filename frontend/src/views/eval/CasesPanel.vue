<template>
  <!-- 用例管理 -->
  <div class="card">
    <div class="section-title">
      <h3>📝 测试用例</h3>
      <div class="row" style="gap:6px">
        <button class="small" @click="bulkOpen = !bulkOpen">批量导入</button>
        <button class="small primary" @click="openCaseModal()">＋ 添加用例</button>
      </div>
    </div>

    <div v-if="bulkOpen" class="bulk-box">
      <div class="hint" style="margin-bottom:8px">
        每行一条：<code>问题&lt;TAB&gt;期望关键词或期望文档名</code>；期望列命中已有文档名时自动按文档 ID 精确判定，否则按关键词判定。
      </div>
      <textarea v-model="bulkText" rows="5" placeholder="例如：如何申请年假？&#9;年假申请流程"></textarea>
      <div class="row" style="margin-top:8px">
        <button class="primary small" :disabled="!bulkText.trim()" @click="importBulk">导入</button>
        <button class="ghost small" @click="bulkOpen = false">取消</button>
      </div>
    </div>

    <div v-if="!currentDs.cases.length" class="empty" style="padding:26px">
      <div class="emoji">📝</div>还没有用例，添加期望命中文档或关键词后即可运行评测
      <div class="empty-actions">
        <button class="primary small" @click="openCaseModal()">＋ 添加用例</button>
        <router-link to="/lab" class="ghost-link small">或在「测试问答」里把一次召回转为用例 →</router-link>
      </div>
    </div>
    <div v-else class="table-scroll">
      <table class="case-table">
        <thead><tr><th style="width:44px">#</th><th>问题</th><th>判据</th><th>备注</th><th style="width:110px">操作</th></tr></thead>
        <tbody>
          <tr v-for="(c, i) in currentDs.cases" :key="c.id">
            <td class="muted">{{ i + 1 }}</td>
            <td>
              <span v-if="c.source === 'feedback'" class="tag amber from-fb" :title="'来自差评 #' + c.source_qa_id + '：由反馈工作台转入，可到历史记录查看原问答'">来自差评</span>
              {{ c.query }}
            </td>
            <td>
              <span v-if="c.criterion === 'doc'" class="tag green">文档：{{ c.expected_docs.map(d => d.name || d.doc_id).join('、') }}</span>
              <span v-else-if="c.criterion === 'keyword'" class="tag">关键词：{{ c.expected_kw }}</span>
              <span v-else class="tag amber">无判据</span>
            </td>
            <td class="muted">{{ c.note || '—' }}</td>
            <td>
              <button class="ghost tiny" @click="openCaseModal(c)">编辑</button>
              <button class="danger tiny" @click="removeCase(c)">删除</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { useEval } from './context'

const { currentDs, bulkOpen, bulkText, importBulk, openCaseModal, removeCase } = useEval()
</script>

<style scoped>
.case-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.case-table th { text-align: left; padding: 10px 12px; background: var(--line-soft); color: var(--text-2); font-weight: 600; white-space: nowrap; }
.case-table td { padding: 10px 12px; border-bottom: 1px solid var(--line-soft); vertical-align: middle; }
.bulk-box { background: var(--line-soft); border-radius: var(--radius-sm); padding: 12px; margin-bottom: 12px; }
.bulk-box textarea { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 12px; }
button.tiny { padding: 3px 8px; font-size: 12px; border-radius: 6px; }
.from-fb { font-size: 11px; padding: 1px 7px; border-radius: 9px; margin-right: 4px; vertical-align: 1px; cursor: help; }
code { background: var(--line-soft); padding: 1px 5px; border-radius: 4px; font-size: 12px; }
.ghost-link { display: inline-flex; align-items: center; padding: 5px 10px; border: 1px solid var(--line); border-radius: 8px; color: var(--primary); font-size: 12.5px; }
.ghost-link:hover { background: var(--primary-soft); border-color: var(--primary); }
</style>
