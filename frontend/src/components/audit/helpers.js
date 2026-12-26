// 审计召回明细抽屉的展示辅助（纯函数）

// 分数三位小数，空值统一显示破折号
export function fmtScore(v) {
  if (v === null || v === undefined || v === '') return '—'
  const n = Number(v)
  return Number.isFinite(n) ? n.toFixed(3) : '—'
}

export function channelLabelOf(channel) {
  return channel === 'mcp' ? 'MCP' : channel === 'rest' ? 'REST' : 'WEB'
}

export function channelClassOf(channel) {
  return channel === 'mcp' ? 'amber' : channel === 'rest' ? '' : 'green'
}

// 查询语句优先取快照，旧记录回退解析 detail 里的 q=
export function extractQuery(log, snapshot) {
  if (snapshot?.query) return snapshot.query
  const d = String(log?.detail || '')
  const m = d.match(/(?:^|\s)q=(.*)$/)
  return m ? m[1] : ''
}

export function fallbackLabel(reason) {
  if (!reason) return '重排序接口调用失败'
  if (reason === 'circuit_open') return '重排序接口连续失败已熔断，稍后自动恢复'
  return reason
}

// 重排说明条：按「是否召回类动作 / 日志是否标记重排 / 快照里的重排元信息」组合出文案
export function buildRerankNote({ isRecallAction, reranked, m, itemsCount, lowLineText }) {
  if (!isRecallAction) return null
  if (reranked && m.applied) {
    const model = m.model ? `（${m.model}）` : ''
    const extra = m.candidates ? `候选 ${m.candidates} 条，` : ''
    const cost = m.elapsed_ms ? `，耗时 ${m.elapsed_ms}ms` : ''
    return {
      kind: 'ok',
      text: `本次经过重排：${m.profile_name || '重排序接口'}${model} 对 ${extra}精排后保留 ${itemsCount} 条${cost}。片段以「精排分」排序，低分参考线按重排轨（${lowLineText}）计算。`,
    }
  }
  if (m.fallback_reason) {
    return {
      kind: 'warn',
      text: `已配置重排序但本次未生效：${fallbackLabel(m.fallback_reason)}。当前片段为粗排顺序与融合分。`,
    }
  }
  if (reranked) {
    return {
      kind: 'ok',
      text: `本次经过重排，片段以归一化精排分排序，低分参考线按重排轨（${lowLineText}）计算。`,
    }
  }
  return {
    kind: 'plain',
    text: `本次未使用重排序：片段按粗排（向量 / 融合）分排序，低分参考线按未重排轨（${lowLineText}）计算。`,
  }
}
