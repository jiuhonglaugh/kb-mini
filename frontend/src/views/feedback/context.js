import { inject } from 'vue'

export const FEEDBACK_KEY = Symbol('feedback-page')

export function useFb() {
  const ctx = inject(FEEDBACK_KEY, null)
  if (!ctx) throw new Error('Feedback context not provided')
  return ctx
}
