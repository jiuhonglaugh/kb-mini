// 团队面板的注入键：外壳 provide 组合式上下文，页签与弹窗 inject 后解构使用
import { inject } from 'vue'

export const TEAM_KEY = Symbol('teamPanel')

export function useTeam() {
  const ctx = inject(TEAM_KEY)
  if (!ctx) throw new Error('TeamPanel context 未提供（组件需放在 TeamPanel 内使用）')
  return ctx
}
