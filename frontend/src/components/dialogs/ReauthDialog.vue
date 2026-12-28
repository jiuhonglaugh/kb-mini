<template>
  <!-- 会话过期重登弹窗：遮罩盖在当前页上，不跳路由不刷新，页面状态与编辑草稿原样保留 -->
  <transition name="cfm">
    <div v-if="reauthState.show" class="ra-mask">
      <div class="ra-box" role="dialog" aria-modal="true" aria-labelledby="ra-title">
        <div class="ra-icon">🔒</div>
        <h3 id="ra-title" class="ra-title">登录已过期</h3>
        <p class="ra-msg">请重新输入密码以继续。当前页面与未保存的编辑内容都会保留。</p>
        <div class="ra-user">
          <span class="ra-user-label">当前账号</span>
          <b class="ra-user-name">{{ authState.user?.username || '—' }}</b>
        </div>
        <div class="ra-field">
          <input
            ref="pwdInput"
            v-model="password"
            type="password"
            placeholder="请输入登录密码"
            autocomplete="current-password"
            :disabled="busy"
            @keyup.enter="submit"
          />
        </div>
        <div v-if="error" class="ra-error">{{ error }}</div>
        <div class="ra-actions">
          <button class="secondary ra-btn" :disabled="busy" @click="logoutToLogin">退出登录</button>
          <button class="primary ra-btn" :disabled="busy || !password" @click="submit">{{ busy ? '登录中…' : '继续' }}</button>
        </div>
      </div>
    </div>
  </transition>
</template>

<script setup>
import { ref, watch, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { reauthState, completeReauth, post } from '../../api'
import { authState, clearUser } from '../../store'

const router = useRouter()
const password = ref('')
const error = ref('')
const busy = ref(false)
const pwdInput = ref(null)

// 每次弹出都清空上次输入并聚焦（弹窗可能多次出现，例如重登后又长时间空闲再次过期）
watch(() => reauthState.show, async (open) => {
  if (!open) return
  password.value = ''
  error.value = ''
  busy.value = false
  await nextTick()
  pwdInput.value?.focus()
})

async function submit() {
  if (busy.value) return
  if (!password.value) { error.value = '请输入密码'; return }
  busy.value = true
  error.value = ''
  try {
    // 静默调用：失败原因由弹窗内联展示，不走全局 toast；此接口的 401 也不会再次触发重登窗
    await post('/api/auth/login', { username: authState.user?.username || '', password: password.value }, { silent: true })
    // 成功后 api.js 已将新的 X-Access-Token 存入备份；这里只负责唤醒挂起的请求（含触发弹窗的保存请求）
    completeReauth(true)
  } catch (e) {
    error.value = e.status === 401 ? '密码不正确，请重新输入'
      : (e.status === 429 ? (e.message || '登录尝试过于频繁，请稍后再试') : (e.message || '登录失败，请重试'))
    password.value = ''
    await nextTick()
    pwdInput.value?.focus()
  } finally {
    busy.value = false
  }
}

async function logoutToLogin() {
  if (busy.value) return
  busy.value = true
  completeReauth(false) // 挂起的请求统一作废（不逐个弹 401 toast）
  clearUser()           // 清用户态：后续 401 不再弹重登窗，App 切到未登录布局
  router.replace('/login')
  try { await post('/api/auth/logout', {}, { silent: true }) } catch {}
}
</script>

<style scoped>
.ra-mask { position: fixed; inset: 0; background: rgba(18,20,34,.5); backdrop-filter: blur(3px); z-index: 10001; display: flex; align-items: center; justify-content: center; padding: 20px; }
.ra-box { width: min(420px, 94vw); background: #fff; border-radius: 18px; padding: 30px 28px 24px; text-align: center; box-shadow: 0 24px 64px rgba(20,30,60,.28); }
.ra-icon { width: 56px; height: 56px; border-radius: 50%; display: flex; align-items: center; justify-content: center; margin: 0 auto 16px; font-size: 27px; background: #eef2ff; color: var(--primary); }
.ra-title { font-size: 18px; margin-bottom: 10px; }
.ra-msg { color: var(--text-2); font-size: 14px; line-height: 1.7; margin-bottom: 16px; }
.ra-user { display: flex; align-items: center; justify-content: space-between; padding: 9px 13px; margin-bottom: 12px; background: var(--line-soft); border-radius: 10px; font-size: 13px; color: var(--text-2); text-align: left; }
.ra-user-name { color: var(--text); font-weight: 600; }
.ra-field input { width: 100%; padding: 12px 14px; border: 1.5px solid #e2e5ef; border-radius: 11px; background: #fff; font-size: 14px; color: #2a2f45; outline: none; transition: all .18s; }
.ra-field input:focus { border-color: #7c6cf0; box-shadow: 0 0 0 4px rgba(124,108,240,.12); }
.ra-error { margin-top: 10px; font-size: 13px; color: var(--danger); line-height: 1.5; text-align: left; }
.ra-actions { display: flex; gap: 12px; justify-content: center; margin-top: 18px; }
.ra-btn { min-width: 112px; height: 40px; padding: 0 18px; border-radius: 10px; font-weight: 600; }
.cfm-enter-active, .cfm-leave-active { transition: opacity .18s; }
.cfm-enter-active .ra-box, .cfm-leave-active .ra-box { transition: transform .18s; }
.cfm-enter-from, .cfm-leave-to { opacity: 0; }
.cfm-enter-from .ra-box, .cfm-leave-to .ra-box { transform: translateY(10px) scale(.97); }
</style>
