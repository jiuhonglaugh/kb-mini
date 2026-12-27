// 反馈页展示辅助（纯函数，页面外壳与各子组件共用）
import { score as fmtScore } from '../../utils/format'

// 某条轨道（未重排 / 已重排）的 top1 均分是否低于参考线
export function trackLow(t, line) {
  return t && t.avg_top !== null && t.avg_top !== undefined && line !== null && line !== undefined && t.avg_top < line
}

// ---------- 反馈来源 / 归因 ----------
export function srcKind(f) {
  if (f.source === 'model') return f.channel === 'rest' ? 'rest' : 'mcp'
  return 'web'
}
export function sourceLabel(f) {
  if (f.source === 'model') {
    if (f.channel === 'mcp') return '模型自动 · MCP'
    if (f.channel === 'rest') return '模型自动 · REST'
    return '模型自动'
  }
  if (!f.channel || f.channel === 'web') return '网页反馈'
  return f.channel.toUpperCase() + ' 反馈'
}
export function causeLabel(c) {
  return c === 'no_hit' ? '无命中' : c === 'low_score' ? '低于参考线' : '命中但答不好'
}
export function causeClass(c) {
  return c === 'no_hit' ? 'red' : c === 'low_score' ? 'amber' : ''
}
// 纯库外反馈：全部原因都是 out_of_scope（不计入差评率，只在「库外待复核」里查看）
export function isOutOfScope(f) {
  const rs = f.reason || []
  return rs.length > 0 && rs.every(c => c === 'out_of_scope')
}
export function fbTag(f) {
  if (f.rating === 1) return { text: '好评', cls: 'green' }
  if (isOutOfScope(f)) return { text: '库外', cls: 'amber' }
  return { text: '差评', cls: 'red' }
}
export function recallText(f) {
  if (!f.hit) return '未命中任何片段'
  const below = f.low_line !== null && f.low_line !== undefined && f.top_score < f.low_line
  return `命中，最高${f.rerank ? '精排' : '融合'}分 ${fmtScore(f.top_score)}（参考线 ${f.low_line}${below ? '，低于参考线' : ''}）`
}

// ---------- 调参建议 ----------
export function sevLabel(s) {
  return s === 'high' ? '高优先级' : s === 'medium' ? '建议' : '参考'
}
export function fieldLabel(k) {
  return k === 'rerank_profile_id' ? '重排接口'
    : k === 'rerank_candidate_multiplier' ? '候选倍率'
      : k === 'rerank_min_score' ? '精排过滤线' : k
}
export function fieldValue(k, v) {
  if (k === 'rerank_profile_id') return Number(v) === 0 ? '清空库级绑定（回退自动解析）' : `绑定接口 #${v}`
  if (k === 'rerank_candidate_multiplier') return Number(v) === 0 ? '沿用全局默认' : `倍率 ${v}`
  if (k === 'rerank_min_score') return Number(v) < 0 ? '沿用全局默认' : `过滤线 ${v}`
  return String(v)
}
export function changeSummary(apply) {
  return Object.entries(apply || {}).map(([k, v]) => `${fieldLabel(k)}：${fieldValue(k, v)}`).join('；')
}
