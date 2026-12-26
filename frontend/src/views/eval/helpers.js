// 评测页展示辅助（纯函数，页面外壳与各子组件共用）
import { score, signed, time as fmtTime } from '../../utils/format'

// 评测指标统一 4 位小数
export const fmt = (v) => score(v, 4)
export { signed, fmtTime }

export function deltaText(v, suffix = '') {
  if (v === null || v === undefined || v === '') return '—'
  const n = Number(v)
  return Number.isFinite(n) ? (n > 0 ? '+' : '') + n.toFixed(2) + suffix : '—'
}

export function deltaClass(v) {
  if (v === null || v === undefined || v === '') return 'flat'
  const n = Number(v)
  return n > 0 ? 'up' : n < 0 ? 'down' : 'flat'
}

export function modeLabel(m) {
  return m === 'ab' ? 'A/B 对比' : m === 'rerank' ? '仅已重排' : '仅未重排'
}

export function triple(m) {
  return m ? `${fmt(m.recall_at_k)} / ${fmt(m.mrr)} / ${fmt(m.ndcg)}` : '—'
}

// 指标对比表行：未重排 / 已重排 / 变化（delta 缺失时用两轨差值兜底）
export function buildMetricRows(m = {}) {
  const a = m.recall || {}
  const b = m.rerank || {}
  const d = m.delta || {}
  const diff = (x, y) => (x != null && y != null ? Number((y - x).toFixed(4)) : null)
  return [
    { key: 'recall_at_k', label: 'Recall@K', desc: '期望文档 / 期望关键词的平均覆盖率', before: a.recall_at_k, after: b.recall_at_k, delta: d.recall_at_k ?? diff(a.recall_at_k, b.recall_at_k) },
    { key: 'mrr', label: 'MRR', desc: '首个相关片段排名倒数的均值', before: a.mrr, after: b.mrr, delta: d.mrr ?? diff(a.mrr, b.mrr) },
    { key: 'ndcg', label: 'nDCG@K', desc: '考虑排序位置的折损累计增益', before: a.ndcg, after: b.ndcg, delta: d.ndcg ?? diff(a.ndcg, b.ndcg) },
    { key: 'hit_rate', label: '命中率', desc: '至少命中一个相关片段的用例占比', before: a.hit_rate, after: b.hit_rate, delta: d.hit_rate ?? diff(a.hit_rate, b.hit_rate) },
    { key: 'avg_hits', label: '平均命中条数', desc: '每题 Top-K 中的相关片段数', before: a.avg_hits, after: b.avg_hits, delta: diff(a.avg_hits, b.avg_hits) },
    { key: 'avg_low_count', label: '平均低分数', desc: '低于 0.45 参考线的片段数（越少越好）', before: a.avg_low_count, after: b.avg_low_count, delta: diff(a.avg_low_count, b.avg_low_count) },
    { key: 'avg_elapsed_ms', label: '平均耗时', desc: '单题检索耗时 ms（越少越好）', before: a.avg_elapsed_ms, after: b.avg_elapsed_ms, delta: d.avg_elapsed_ms ?? diff(a.avg_elapsed_ms, b.avg_elapsed_ms) },
  ]
}
