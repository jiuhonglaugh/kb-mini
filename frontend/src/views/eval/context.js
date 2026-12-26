import { inject } from 'vue'

export const EVAL_KEY = Symbol('eval-page')

export function useEval() {
  const ctx = inject(EVAL_KEY, null)
  if (!ctx) throw new Error('Eval context not provided')
  return ctx
}
