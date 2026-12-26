import { createRouter, createWebHistory } from 'vue-router'
import Setup from './views/Setup.vue'
import Login from './views/Login.vue'
import Home from './views/Home.vue'
import KBDetail from './views/KBDetail.vue'
import Tokens from './views/Tokens.vue'
import Settings from './views/Settings.vue'
import Profiles from './views/Profiles.vue'
import Teams from './views/Teams.vue'
import Users from './views/Users.vue'
import Lab from './views/Lab.vue'
import Eval from './views/Eval.vue'
import History from './views/History.vue'
import Feedback from './views/Feedback.vue'
import Audit from './views/Audit.vue'
import Dashboard from './views/Dashboard.vue'
import ChunkDev from './views/ChunkDev.vue'
import Backup from './views/Backup.vue'
import Security from './views/Security.vue'
import { authState, loadUser } from './store'

const routes = [
  { path: '/setup', component: Setup },
  { path: '/login', component: Login },
  { path: '/', component: Dashboard },
  { path: '/kbs', component: Home },
  { path: '/kb/:id', component: KBDetail },
  { path: '/lab', component: Lab },
  { path: '/eval', component: Eval },
  { path: '/chunk-dev', component: ChunkDev, meta: { developer: true } },
  { path: '/history', component: History },
  { path: '/feedback', component: Feedback },
  { path: '/tokens', component: Tokens },
  { path: '/settings', component: Settings },
  { path: '/profiles', component: Profiles },
  { path: '/users', component: Users, meta: { cap: 'user.manage' } },
  { path: '/teams', component: Teams },
  { path: '/audit', component: Audit, meta: { cap: 'audit.view' } },
  { path: '/backup', component: Backup, meta: { admin: true } },
  { path: '/security', component: Security, meta: { admin: true } },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// 管理员页面：未登录或非管理员直接挡回概览
// 注意：刷新页面时 authState.user 还是空的（要等 App onMounted 才 loadUser），
// 若此时直接判定会把 /backup 误挡回首页。这里先等身份恢复完成再判断。
router.beforeEach(async (to) => {
  if (!authState.ready) {
    await loadUser()
  }
  const u = authState.user
  if (to.meta?.admin) {
    if (!u || !u.is_admin) return '/'
  }
  if (to.meta?.cap) {
    const allowed = !!u?.is_admin || (u?.capabilities || []).includes(to.meta.cap)
    if (!allowed) return '/'
  }
  // 只读用户（无任何可编辑资源）不可进入解析与切块
  if (to.meta?.developer && u?.is_readonly) return '/'
  return true
})

export default router
