// 审计召回明细抽屉的注入键：外壳 provide 上下文，摘要与片段列表 inject 使用
import { inject } from 'vue'

export const AUDIT_KEY = Symbol('auditRecallDrawer')

export function useAudit() {
  const ctx = inject(AUDIT_KEY)
  if (!ctx) throw new Error('Audit context 未提供（组件需放在 AuditRecallDrawer 内使用）')
  return ctx
}
