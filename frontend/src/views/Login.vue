<template>
  <div class="auth-page">
    <!-- 左侧品牌展示 -->
    <aside class="auth-aside">
      <div class="glow glow-a"></div>
      <div class="glow glow-b"></div>
      <div class="aside-inner">
        <div class="brand-lockup">
          <div class="brand-mark">K</div>
          <span class="brand-text">KB Mini</span>
        </div>
        <div class="aside-hero">
          <h2>让每一份知识<br />都触手可及</h2>
          <p>轻量、私有、易用的个人知识库。<br />上传文档，即可语义检索与问答。</p>
        </div>
        <ul class="feature-list">
          <li><span class="fi">✦</span> 多格式文档，拖拽批量入库</li>
          <li><span class="fi">✦</span> 语义检索，精准召回片段</li>
          <li><span class="fi">✦</span> 内置 MCP，工具随时调用</li>
          <li><span class="fi">✦</span> 多用户隔离，数据安全可控</li>
        </ul>
        <div class="aside-foot">轻量知识库 · 为个人而生</div>
      </div>
    </aside>

    <!-- 右侧表单 -->
    <main class="auth-main">
      <div class="auth-card">
        <div class="mobile-brand">
          <div class="brand-mark">K</div>
          <span>KB Mini</span>
        </div>
        <h1>欢迎回来</h1>
        <p class="subtitle">登录以继续管理你的知识库</p>

        <transition name="fade">
          <div v-if="error" class="error-box">
            <span class="error-icon">⚠</span>
            <div class="error-body">
              <div class="error-title">登录失败</div>
              <div class="error-msg">{{ error }}</div>
            </div>
            <button class="error-close" @click="error = ''" aria-label="关闭">×</button>
          </div>
        </transition>

        <form @submit.prevent="submit">
          <div class="field">
            <label>用户名</label>
            <div class="input-wrap">
              <span class="input-ico">◉</span>
              <input v-model="username" placeholder="请输入用户名" autocomplete="username" :class="{ invalid: error }" />
            </div>
          </div>
          <div class="field">
            <label>密码</label>
            <div class="input-wrap">
              <span class="input-ico">⚿</span>
              <input v-model="password" type="password" placeholder="请输入密码" autocomplete="current-password" :class="{ invalid: error }" />
            </div>
          </div>
          <button class="submit-btn" type="submit" :disabled="busy">
            <span>{{ busy ? '登录中…' : '登 录' }}</span>
            <span v-if="!busy" class="arrow">→</span>
          </button>
        </form>
        <div class="tip">账号由管理员创建，如需账号请联系管理员</div>
      </div>
    </main>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { post } from '../api'
import { loadUser } from '../store'

const router = useRouter()
const username = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)

async function submit() {
  error.value = ''
  if (!username.value.trim() || !password.value) {
    error.value = '请输入用户名和密码'
    return
  }
  busy.value = true
  try {
    await post('/api/auth/login', { username: username.value, password: password.value }, { silent: true })
    await loadUser() // 立即刷新全局用户状态，侧边栏无需刷新即可出现
    router.replace('/')
  } catch (e) {
    error.value = e.status === 401 ? '用户名或密码不正确，请检查后重试' : e.message
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.auth-page { min-height: 100vh; display: flex; background: #f5f6fb; }

/* 左侧品牌区 */
.auth-aside {
  position: relative; overflow: hidden; flex: 1 1 46%; max-width: 620px;
  background: linear-gradient(150deg, #4338ca 0%, #5b4bd8 45%, #7c5cf0 100%);
  color: #fff;
}
.glow { position: absolute; border-radius: 50%; filter: blur(2px); pointer-events: none; }
.glow-a { width: 420px; height: 420px; top: -120px; right: -140px; background: radial-gradient(circle, rgba(255,255,255,.22), transparent 70%); }
.glow-b { width: 360px; height: 360px; bottom: -120px; left: -100px; background: radial-gradient(circle, rgba(167,139,250,.45), transparent 70%); }
.aside-inner { position: relative; z-index: 1; height: 100%; min-height: 100vh; display: flex; flex-direction: column; padding: 44px 52px; }
.brand-lockup { display: flex; align-items: center; gap: 12px; }
.brand-mark { width: 42px; height: 42px; border-radius: 11px; background: linear-gradient(135deg, #818cf8, #a78bfa); display: flex; align-items: center; justify-content: center; font-size: 22px; font-weight: 800; box-shadow: 0 8px 20px rgba(0,0,0,.18); }
.brand-text { font-size: 19px; font-weight: 700; letter-spacing: .3px; }
.aside-hero { margin: auto 0 0; }
.aside-hero h2 { font-size: 40px; line-height: 1.3; font-weight: 800; margin: 0 0 18px; letter-spacing: .5px; }
.aside-hero p { font-size: 15px; line-height: 1.9; color: rgba(255,255,255,.82); margin: 0; }
.feature-list { list-style: none; padding: 0; margin: 34px 0 0; display: grid; gap: 14px; }
.feature-list li { display: flex; align-items: center; gap: 12px; font-size: 14px; color: rgba(255,255,255,.92); }
.fi { width: 26px; height: 26px; flex-shrink: 0; display: flex; align-items: center; justify-content: center; border-radius: 8px; background: rgba(255,255,255,.16); font-size: 13px; }
.aside-foot { margin-top: 44px; font-size: 12px; color: rgba(255,255,255,.55); }

/* 右侧表单区 */
.auth-main { flex: 1 1 54%; display: flex; align-items: center; justify-content: center; padding: 40px 24px; }
.auth-card { width: 100%; max-width: 400px; }
.mobile-brand { display: none; }
.auth-card h1 { font-size: 27px; font-weight: 800; margin: 0 0 8px; color: #1e2440; }
.subtitle { color: #8a90a6; font-size: 14px; margin: 0 0 30px; }

.field { margin-bottom: 18px; }
.field label { display: block; font-size: 13px; font-weight: 600; color: #4a5068; margin-bottom: 8px; }
.input-wrap { position: relative; }
.input-ico { position: absolute; left: 14px; top: 50%; transform: translateY(-50%); color: #a8aec2; font-size: 14px; }
.input-wrap input {
  width: 100%; padding: 13px 14px 13px 40px; border: 1.5px solid #e2e5ef; border-radius: 11px;
  background: #fff; font-size: 14px; color: #2a2f45; outline: none; transition: all .18s;
}
.input-wrap input::placeholder { color: #b7bccd; }
.input-wrap input:focus { border-color: #7c6cf0; box-shadow: 0 0 0 4px rgba(124,108,240,.12); }
.input-wrap input.invalid { border-color: #ef9a9e; box-shadow: 0 0 0 4px rgba(239,154,158,.12); }

.submit-btn {
  width: 100%; margin-top: 8px; padding: 14px; border: none; border-radius: 11px; cursor: pointer;
  background: linear-gradient(135deg, #5b4bd8, #7c5cf0); color: #fff; font-size: 15px; font-weight: 700;
  display: flex; align-items: center; justify-content: center; gap: 10px;
  box-shadow: 0 8px 22px rgba(91,75,216,.32); transition: transform .15s, box-shadow .15s, opacity .15s;
}
.submit-btn:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 12px 26px rgba(91,75,216,.4); }
.submit-btn:disabled { opacity: .7; cursor: not-allowed; }
.arrow { font-size: 17px; }
.tip { margin-top: 22px; text-align: center; font-size: 12px; color: #a0a5b8; }

/* 错误提示卡 */
.error-box {
  display: flex; align-items: flex-start; gap: 11px; text-align: left;
  background: #fff5f5; border: 1px solid #f7d4d6; border-left: 3px solid #e5484d;
  border-radius: 11px; padding: 13px 14px; margin-bottom: 22px;
}
.error-icon { font-size: 19px; color: #e5484d; line-height: 1.2; }
.error-body { flex: 1; }
.error-title { font-weight: 700; color: #b02a2f; font-size: 13px; }
.error-msg { color: #c23b40; font-size: 12.5px; margin-top: 3px; line-height: 1.5; }
.error-close { border: none; background: transparent; color: #c0484d; font-size: 20px; line-height: 1; cursor: pointer; padding: 0 2px; }
.error-close:hover { color: #8f1d21; }
.fade-enter-active, .fade-leave-active { transition: opacity .22s, transform .22s; }
.fade-enter-from, .fade-leave-to { opacity: 0; transform: translateY(-6px); }

/* 窄屏：收起品牌区，改为顶部小 logo */
@media (max-width: 900px) {
  .auth-aside { display: none; }
  .auth-main {
    flex: 1;
    padding: calc(24px + env(safe-area-inset-top, 0px)) calc(24px + env(safe-area-inset-right, 0px)) calc(24px + env(safe-area-inset-bottom, 0px)) calc(24px + env(safe-area-inset-left, 0px));
  }
  .mobile-brand { display: flex; align-items: center; gap: 10px; margin-bottom: 28px; font-size: 18px; font-weight: 700; color: #1e2440; }
  .mobile-brand .brand-mark { background: linear-gradient(135deg, #5b4bd8, #7c5cf0); }
}
</style>
