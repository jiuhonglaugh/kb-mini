import { inject } from 'vue'

export const KB_KEY = Symbol('kb-detail')

export function useKb() {
  const ctx = inject(KB_KEY, null)
  if (!ctx) throw new Error('KBDetail context not provided')
  return ctx
}

// 通用查询串拼接
export function q(kv) {
  return '?' + Object.entries(kv).map(([a, b]) => `${a}=${b}`).join('&')
}

// 文件大小展示
export function fmtSize(bytes) {
  const n = Number(bytes) || 0
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / 1024 / 1024).toFixed(2)} MB`
}
