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

// ---- 问题改写（Query Rewrite）展示辅助 ----
export function rewriteModeLabel(mode) {
  if (mode === 'always') return '总是改写'
  if (mode === 'fallback') return '低分兜底'
  return '关闭'
}

export function rewriteSourceLabel(source, tokenName) {
  if (source === 'token') return tokenName ? `来源：Token「${tokenName}」设置` : '来源：Token 设置'
  if (source === 'param') return '来源：本次请求参数'
  return '来源：网页端默认'
}

export function rewriteReasonLabel(reason) {
  const r = String(reason || '')
  if (!r) return ''
  if (r === 'no_llm') return '未配置可用的问答接口（需在「模型接口」配置并启用带 API Key 的问答接口）'
  if (r === 'not_low') return '首次召回最高分不低于低分线，未触发低分兜底'
  if (r === 'rewrite_empty') return '模型未返回有效的改写查询，已按原始问题检索'
  if (r.startsWith('rewrite_failed')) return '改写调用失败，已回退原始问题检索：' + r.slice(r.indexOf(':') + 1).trim()
  if (r.startsWith('variant_search_failed')) return '改写查询检索失败，已保留原始召回结果：' + r.slice(r.indexOf(':') + 1).trim()
  return r
}
