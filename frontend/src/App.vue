<template>
  <div class="app-shell" :class="{ 'auth-mode': !user }" @touchstart.passive="onTouchStart" @touchend.passive="onTouchEnd">
    <!-- Toast 通知（vue-sonner，全局单例） -->
    <Toaster position="top-right" rich-colors :expand="false" :visible-toasts="4" />

    <!-- 全局确认弹窗（含带勾选项的确认） -->
    <ConfirmDialogs />

    <!-- 会话过期重登弹窗（不跳路由，保留当前页面与编辑草稿） -->
    <ReauthDialog />

    <!-- 修改密码弹窗 -->
    <ChangePasswordDialog v-model="pwdOpen" />

    <!-- PWA 安装引导（桌面 / 主屏幕） -->
    <PwaInstallDialog ref="pwaDlg" />

    <!-- 身份判定中：完整覆盖，避免内容区先渲染、侧边栏后出现的割裂 -->
    <div v-if="!ready" class="boot-screen">
      <div class="boot-logo">K</div>
      <div class="boot-spin"></div>
      <div class="boot-text">正在加载 KB Mini…</div>
    </div>

    <template v-else>
      <!-- 未登录：初始化向导 / 登录页全屏显示 -->
      <template v-if="!user">
        <router-view />
      </template>

      <!-- 已登录：侧边栏布局 -->
      <template v-else>
        <!-- 移动端顶栏 -->
        <header class="mobile-topbar">
          <button class="hamburger" @click="drawerOpen = true" aria-label="打开菜单">
            <Menu :size="21" />
          </button>
          <div class="mt-brand"><span class="mt-logo">K</span> KB Mini</div>
          <div class="mt-user" :title="user.username">{{ user.username.slice(0, 1).toUpperCase() }}</div>
        </header>
        <!-- 抽屉遮罩 -->
        <transition name="fade">
          <div v-if="drawerOpen" class="drawer-mask" @click="drawerOpen = false"></div>
        </transition>
        <aside class="sidebar" :class="{ collapsed: sideCollapsed, 'drawer-open': drawerOpen }">
          <div class="side-brand">
            <div class="logo">K</div>
            <div class="brand-text">
              <div class="brand-name">KB Mini</div>
              <div class="brand-sub">轻量知识库</div>
            </div>
            <button class="side-toggle" @click="toggleSide" :title="sideCollapsed ? '展开侧边栏' : '折叠侧边栏'" :aria-label="sideCollapsed ? '展开侧边栏' : '折叠侧边栏'">
              <ChevronLeft :size="16" class="chev" />
            </button>
            <button class="drawer-close" @click="drawerOpen = false" aria-label="关闭菜单"><X :size="20" /></button>
          </div>
          <SideNav :user="user" :collapsed="sideCollapsed" />
          <div class="side-bottom">
            <!-- PWA：安装到桌面 / 主屏幕（已以独立应用运行时不再显示） -->
            <button v-if="!pwa.installed" class="install-entry ghost" :class="{ 'can-prompt': pwa.canPrompt }" @click="pwaDlg?.start()" :title="pwa.canPrompt ? '把 KB Mini 安装到桌面' : '安装到桌面 / 主屏幕（查看步骤）'">
              <span class="ie-icon"><Download :size="16" /></span>
              <span class="ie-text">安装到桌面</span>
              <span v-if="pwa.canPrompt" class="ie-dot" aria-hidden="true"></span>
            </button>
            <div class="user-chip" :class="{ open: userMenuOpen }" @click="toggleUserMenu" title="账户菜单">
              <div class="avatar">{{ user.username.slice(0, 1).toUpperCase() }}</div>
              <div class="user-meta">
                <div class="user-name" :title="user.username">{{ user.username }}</div>
                <div class="user-role">{{ user.is_admin ? '管理员' : '普通用户' }}</div>
              </div>
              <ChevronDown :size="15" class="user-chev" />
              <transition name="menu">
                <div v-if="userMenuOpen" class="user-popup" @click.stop>
                  <button class="popup-item ghost" @click="openPwd"><Lock :size="15" class="pi-icon" /> 修改密码</button>
                  <button class="popup-item ghost danger-item" @click="logout"><LogOut :size="15" class="pi-icon" /> 退出登录</button>
                </div>
              </transition>
            </div>
          </div>
        </aside>
        <div v-if="userMenuOpen" class="menu-mask" @click="closeUserMenu"></div>
        <main class="content">
          <!-- 缓存各页面状态：切换菜单时保留滚动位置、分页、预览、重建进度条等 -->
          <router-view v-slot="{ Component }">
            <keep-alive>
              <component :is="Component" :key="viewKey" />
            </keep-alive>
          </router-view>
        </main>
      </template>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { Menu, X, ChevronLeft, ChevronDown, Lock, LogOut, Download } from 'lucide-vue-next'
import { get, post, toast, suppressAuthErrors } from './api'
import { authState, loadUser, clearUser } from './store'
import { loadScopes, resetScopes } from './composables/useScope'
import { pwa } from './pwa'
import SideNav from './components/layout/SideNav.vue'
import ConfirmDialogs from './components/dialogs/ConfirmDialogs.vue'
import ReauthDialog from './components/dialogs/ReauthDialog.vue'
import ChangePasswordDialog from './components/dialogs/ChangePasswordDialog.vue'
import PwaInstallDialog from './components/dialogs/PwaInstallDialog.vue'

const router = useRouter()
const route = useRoute()
const user = computed(() => authState.user)
const ready = ref(false)

// keep-alive 的缓存键：这些页面的 query 只是「页内状态」（当前页签 / 范围 / 类型），
// 由页面自己 watch 地址栏；若把 query 拼进 key，每次切页签或切团队都会整页销毁重建，表现为明显卡顿和闪烁。
const SELF_QUERY_PATHS = new Set(['/teams', '/profiles', '/dashboard', '/feedback'])
const viewKey = computed(() => (SELF_QUERY_PATHS.has(route.path) ? route.path : route.fullPath))

// 空间范围选项跟随登录态：登录/切换账号重新拉取，退出时清空
watch(() => authState.user?.id, (id) => {
  if (id) loadScopes(true)
  else resetScopes()
}, { immediate: true })

// 移动端抽屉
const drawerOpen = ref(false)
watch(() => route.fullPath, () => { drawerOpen.value = false })

// 手机端边缘手势：左缘右滑打开抽屉、抽屉内左滑关闭（补足「点不到汉堡按钮」时的操作路径）
let touchStart = null
function onTouchStart(e) {
  if (!user.value || e.touches.length !== 1) { touchStart = null; return }
  const t = e.touches[0]
  touchStart = { x: t.clientX, y: t.clientY, fromEdge: t.clientX <= 28 }
}
function onTouchEnd(e) {
  if (!user.value || !touchStart || !e.changedTouches.length) { touchStart = null; return }
  const t = e.changedTouches[0]
  const s = touchStart
  touchStart = null
  const dx = t.clientX - s.x
  const dy = t.clientY - s.y
  if (Math.abs(dx) < 60 || Math.abs(dx) < Math.abs(dy) * 1.4) return
  if (!drawerOpen.value && s.fromEdge && dx > 0) drawerOpen.value = true
  else if (drawerOpen.value && dx < 0 && s.x < 300) drawerOpen.value = false
}

// 侧边栏折叠状态（持久化）
const sideCollapsed = ref(localStorage.getItem('kb_side_collapsed') === '1')
function toggleSide() {
  sideCollapsed.value = !sideCollapsed.value
  localStorage.setItem('kb_side_collapsed', sideCollapsed.value ? '1' : '0')
}

onMounted(async () => {
  // 先判定登录态；这一步完成前只显示 loading，不渲染内容区
  const loggedIn = await loadUser()
  if (loggedIn) {
    ready.value = true
    return
  }
  // 未登录：判断是否已有用户，决定去初始化向导还是登录页
  try {
    const status = await get('/api/auth/status', { silent: true })
    router.replace(status && !status.initialized ? '/setup' : '/login')
  } catch {
    router.replace('/login')
  } finally {
    // 等路由跳转后标记完成，保证登录页/初始化页与布局一次性呈现
    ready.value = true
  }
})

async function logout() {
  // 打开静默窗口：退出期间任何 401（凭证已失效）都不弹错误提示
  suppressAuthErrors(1500)
  try { await post('/api/auth/logout', {}, { silent: true }) } catch {}
  clearUser()
  router.replace('/login')
  toast('已安全退出登录', 'success')
}

// 左下用户菜单（点击展开/收起）
const userMenuOpen = ref(false)
function toggleUserMenu() { userMenuOpen.value = !userMenuOpen.value }
function closeUserMenu() { userMenuOpen.value = false }

// 修改密码弹窗 / PWA 安装引导
const pwdOpen = ref(false)
const pwaDlg = ref(null)
function openPwd() {
  userMenuOpen.value = false
  pwdOpen.value = true
}
</script>

<style scoped>
.app-shell { display: flex; height: 100vh; overflow: hidden; }
/* 未登录时退出 flex，让登录/初始化页自己占满宽度并居中 */
.app-shell.auth-mode { display: block; height: 100vh; overflow: auto; }

/* 身份判定加载态 */
.boot-screen {
  position: fixed; inset: 0; z-index: 50; display: flex; flex-direction: column;
  align-items: center; justify-content: center; gap: 18px;
  background: linear-gradient(150deg, #eef2ff, #f5f6fb);
}
.boot-logo {
  width: 58px; height: 58px; border-radius: 15px; display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #5b4bd8, #7c5cf0); color: #fff; font-size: 28px; font-weight: 800;
  box-shadow: 0 10px 26px rgba(91,75,216,.3);
}
.boot-spin { width: 26px; height: 26px; border-radius: 50%; border: 3px solid #dcd9f6; border-top-color: #6b59e8; animation: spin .8s linear infinite; }
.boot-text { font-size: 13px; color: #8a90a6; }
@keyframes spin { to { transform: rotate(360deg); } }

.sidebar {
  width: 232px; flex-shrink: 0; background: var(--sidebar); color: #fff;
  display: flex; flex-direction: column; position: sticky; top: 0; height: 100vh;
  transition: width .2s ease;
  z-index: 30; /* 高于 menu-mask(20)，保证用户菜单项可被点击 */
}
.side-brand { display: flex; align-items: center; gap: 12px; padding: 22px 16px 22px 20px; border-bottom: 1px solid rgba(255,255,255,.08); position: relative; }
.brand-text { min-width: 0; flex: 1; }
.logo { width: 38px; height: 38px; border-radius: 10px; background: linear-gradient(135deg, #6366f1, #8b5cf6); display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 20px; flex-shrink: 0; }
.brand-name { font-weight: 700; font-size: 16px; white-space: nowrap; }
.brand-sub { font-size: 11px; color: #8b93ab; white-space: nowrap; }
.side-toggle {
  position: absolute; right: -14px; top: 50%; transform: translateY(-50%);
  width: 28px; height: 28px; border-radius: 9px; border: 1px solid var(--line);
  background: #fff; color: var(--primary);
  display: flex; align-items: center; justify-content: center; cursor: pointer;
  box-shadow: 0 3px 10px rgba(20,30,60,.16); z-index: 5; padding: 0;
  transition: background .18s, color .18s, box-shadow .18s, transform .18s;
}
.side-toggle .chev { transition: transform .25s ease; }
.side-toggle:hover { background: linear-gradient(135deg, var(--primary), var(--primary-2)); color: #fff; border-color: transparent; box-shadow: 0 5px 16px rgba(79,70,229,.42); transform: translateY(-50%) scale(1.06); }
.side-toggle:active { transform: translateY(-50%) scale(.96); }
/* 折叠后箭头方向翻转，指示"展开" */
.sidebar.collapsed .side-toggle .chev { transform: rotate(180deg); }
.side-bottom { padding: 16px; border-top: 1px solid rgba(255,255,255,.08); position: relative; }

/* PWA「安装到桌面」入口：深色侧栏里的轻量入口，支持一键安装时右上角带一个小圆点 */
.install-entry {
  width: 100%; justify-content: flex-start; gap: 10px;
  padding: 9px 12px; margin-bottom: 10px;
  background: rgba(255,255,255,.05); border: 1px solid rgba(255,255,255,.1);
  color: #c9d0e4; border-radius: 9px; font-size: 13px; font-weight: 500;
  transition: background .15s, border-color .15s, color .15s;
}
.install-entry:hover:not(:disabled) {
  background: rgba(255,255,255,.12); border-color: rgba(255,255,255,.18); color: #fff; transform: none;
}
.install-entry.can-prompt { background: linear-gradient(135deg, rgba(99,102,241,.42), rgba(139,92,246,.34)); border-color: rgba(167,139,250,.4); color: #fff; }
.install-entry .ie-icon { display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; }
.install-entry .ie-text { white-space: nowrap; }
.install-entry .ie-dot { width: 7px; height: 7px; border-radius: 50%; background: #4ade80; margin-left: auto; box-shadow: 0 0 0 3px rgba(74,222,128,.18); }
.user-chip { display: flex; align-items: center; gap: 10px; padding: 8px; background: rgba(255,255,255,.05); border-radius: 10px; cursor: pointer; position: relative; transition: background .15s; }
.user-chip:hover, .user-chip.open { background: rgba(255,255,255,.12); }
.avatar { width: 34px; height: 34px; border-radius: 50%; background: #6366f1; display: flex; align-items: center; justify-content: center; font-weight: 700; flex-shrink: 0; }
.user-meta { min-width: 0; overflow: hidden; flex: 1; }
.user-name { font-size: 13px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.user-role { font-size: 11px; color: #8b93ab; white-space: nowrap; }
.user-chev { color: #8b93ab; flex-shrink: 0; transition: transform .2s; }
.user-chip.open .user-chev { transform: rotate(180deg); }

/* 用户弹出菜单：定位在 chip 上方，深色主题贴合侧栏 */
.user-popup {
  position: absolute; bottom: calc(100% + 8px); left: 0; right: 0;
  background: var(--sidebar-2); border: 1px solid rgba(255,255,255,.12); border-radius: 11px; padding: 6px;
  box-shadow: 0 12px 30px rgba(0,0,0,.4); z-index: 30; min-width: 150px;
}
.popup-item {
  width: 100%; display: flex; align-items: center; gap: 9px;
  padding: 9px 11px; border-radius: 7px; font-size: 13px; text-align: left;
  color: #c9d0e4; background: transparent; border-color: transparent; white-space: nowrap;
}
.popup-item:hover, .popup-item.ghost:hover { background: #38405e; color: #fff; border-color: transparent; transform: none; }
.popup-item.danger-item { color: #ff9095; }
.popup-item.danger-item:hover, .popup-item.ghost.danger-item:hover { background: #5a2f38; color: #ffb3b6; }
.pi-icon { flex-shrink: 0; }
.menu-enter-active, .menu-leave-active { transition: opacity .15s, transform .15s; }
.menu-enter-from, .menu-leave-to { opacity: 0; transform: translateY(6px); }
.menu-mask { position: fixed; inset: 0; z-index: 20; }

.content { flex: 1; min-width: 0; min-height: 0; padding: 26px 32px 40px; width: 100%; height: 100vh; overflow: auto; background: var(--bg); }

/* 移动端顶栏 & 抽屉（默认隐藏，窄屏启用） */
.mobile-topbar { display: none; }
.drawer-close { display: none; }
.drawer-mask { display: none; }
.fade-enter-active, .fade-leave-active { transition: opacity .22s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }

/* 折叠态：仅显示图标 */
.sidebar.collapsed { width: 68px; }
.sidebar.collapsed .side-brand { padding: 22px 15px; justify-content: center; }
.sidebar.collapsed .brand-text { display: none; }
.sidebar.collapsed .side-toggle { right: -13px; }
.sidebar.collapsed .user-meta, .sidebar.collapsed .user-chev { display: none; }
.sidebar.collapsed .user-chip { justify-content: center; padding: 8px 0; }
.sidebar.collapsed .install-entry { justify-content: center; padding: 9px 0; }
.sidebar.collapsed .install-entry .ie-text, .sidebar.collapsed .install-entry .ie-dot { display: none; }
/* 折叠态弹出菜单改为从头像右侧展开，避免被窄侧栏裁切 */
.sidebar.collapsed .user-popup { left: calc(100% + 8px); right: auto; bottom: -8px; }

/* ===== 移动端抽屉布局 =====
   触屏设备（含折叠屏 / 小平板）即使 CSS 视口偏宽也走抽屉，避免桌面折叠态的 68px
   细侧栏与 -14px 外挂折叠按钮在手机上难以点中。 */
@media (max-width: 860px), (pointer: coarse) {
  /* 先写 100vh 再写 100dvh：不支持 dvh 的老 WebView / 浏览器自动回退到 100vh */
  .app-shell { display: flex; flex-direction: column; height: 100vh; height: 100dvh; }
  .app-shell.auth-mode { display: block; height: 100vh; height: 100dvh; overflow: auto; }
  .mobile-topbar {
    display: flex; align-items: center; gap: 12px; flex-shrink: 0;
    position: sticky; top: 0; z-index: 25;
    height: calc(56px + env(safe-area-inset-top, 0px));
    padding: env(safe-area-inset-top, 0px) calc(16px + env(safe-area-inset-right, 0px)) 0 calc(16px + env(safe-area-inset-left, 0px));
    background: var(--sidebar); color: #fff;
    box-shadow: 0 2px 12px rgba(20,24,40,.18);
  }
  .hamburger {
    width: 44px; height: 44px; padding: 0; flex-shrink: 0;
    background: rgba(255,255,255,.1); border-color: transparent; color: #fff;
    touch-action: manipulation;
  }
  .hamburger:hover:not(:disabled) { background: rgba(255,255,255,.18); color: #fff; }
  .mt-brand { display: flex; align-items: center; gap: 9px; font-weight: 700; font-size: 16px; flex: 1; }
  .mt-logo {
    width: 28px; height: 28px; border-radius: 8px; display: inline-flex;
    align-items: center; justify-content: center; font-weight: 800; font-size: 15px;
    background: linear-gradient(135deg, #6366f1, #8b5cf6);
  }
  .mt-user {
    width: 36px; height: 36px; border-radius: 50%; flex-shrink: 0;
    background: #6366f1; display: flex; align-items: center; justify-content: center;
    font-weight: 700; font-size: 13px;
  }
  .drawer-mask {
    display: block; position: fixed; inset: 0; z-index: 28;
    background: rgba(15,18,32,.5); backdrop-filter: blur(2px);
  }
  .sidebar {
    position: fixed; top: 0; left: 0; bottom: 0; z-index: 29;
    width: min(272px, 84vw); height: 100dvh;
    padding-top: env(safe-area-inset-top, 0px);
    transform: translateX(-100%); transition: transform .24s ease;
    box-shadow: 8px 0 40px rgba(15,18,32,.3);
  }
  .sidebar.drawer-open { transform: translateX(0); }
  /* 抽屉态下强制展开文字，忽略手动折叠 */
  .sidebar.collapsed { width: min(272px, 84vw); }
  .sidebar.collapsed .brand-text, .sidebar.collapsed .user-meta,
  .sidebar.collapsed .user-chev { display: revert; }
  .sidebar.collapsed .side-brand { justify-content: flex-start; }
  .sidebar.collapsed .user-chip { justify-content: flex-start; padding: 8px; }
  .sidebar.collapsed .install-entry { justify-content: flex-start; padding: 9px 12px; }
  .sidebar.collapsed .install-entry .ie-text { display: revert; }
  .side-toggle { display: none; }
  .drawer-close {
    display: flex; position: absolute; right: 10px; top: calc(50% + env(safe-area-inset-top, 0px) / 2);
    transform: translateY(-50%);
    width: 40px; height: 40px; padding: 0; border-color: transparent;
    background: rgba(255,255,255,.1); color: #fff; align-items: center; justify-content: center;
    touch-action: manipulation;
  }
  .drawer-close:hover:not(:disabled) { background: rgba(255,255,255,.2); color: #fff; transform: translateY(-50%); }
  .install-entry, .user-chip { min-height: 44px; touch-action: manipulation; }
  .user-popup, .sidebar.collapsed .user-popup { left: 0; right: 0; bottom: calc(100% + 8px); }
  .popup-item { min-height: 44px; touch-action: manipulation; }
  /* 移动端必须保留 .content 作为滚动容器：外层 html/body/#app/.app-shell 都是
     overflow:hidden。改用 flex 占满顶栏以下的剩余高度（不再硬算 100dvh - 顶栏），
     避免 PWA 独立窗口下 dvh 与安全区不一致导致底部留出空白；底部内边距纳入
     safe-area-inset-bottom，让内容避开手势条、背景铺满整个视口。 */
  .content {
    flex: 1 1 auto;
    min-height: 0;
    padding: 18px calc(14px + env(safe-area-inset-right, 0px)) calc(18px + env(safe-area-inset-bottom, 0px)) calc(14px + env(safe-area-inset-left, 0px));
    overflow-y: auto; -webkit-overflow-scrolling: touch;
  }
}
</style>
