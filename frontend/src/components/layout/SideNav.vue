<template>
  <nav class="side-nav" :class="{ collapsed }" aria-label="主导航">
    <template v-for="sec in sections" :key="sec.title || 'main'">
      <div v-if="sec.title" class="nav-group">{{ sec.title }}</div>
      <router-link
        v-for="it in sec.items"
        :key="it.to"
        :to="it.to"
        class="nav-item"
        :class="{ active: isActive(it.to) }"
        :title="it.label"
      >
        <span class="nav-icon"><component :is="it.icon" :size="18" /></span>
        <span class="nav-label">{{ it.label }}</span>
      </router-link>
    </template>
  </nav>
</template>

<script setup>
// 侧边导航：按「工作台 / 配置 / 高级 / 管理」分组，条目由配置表驱动，按角色与能力过滤
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import {
  LayoutDashboard, BookOpen, FlaskConical, BarChart3, Code2, History,
  MessageSquareWarning, KeyRound, Settings, Users, UserCog, ShieldCheck,
  ShieldAlert, DatabaseBackup, Boxes,
} from 'lucide-vue-next'

const props = defineProps({
  user: { type: Object, required: true },
  collapsed: { type: Boolean, default: false },
})
const route = useRoute()

const caps = computed(() => props.user?.capabilities || [])
const canManageUsers = computed(() => !!props.user?.is_admin || caps.value.includes('user.manage'))
const canViewAudit = computed(() => !!props.user?.is_admin || caps.value.includes('audit.view'))

const sections = computed(() => {
  const workbench = [
    { to: '/', label: '概览', icon: LayoutDashboard },
    { to: '/kbs', label: '知识库', icon: BookOpen },
    { to: '/lab', label: '测试问答', icon: FlaskConical },
    { to: '/eval', label: '检索评测', icon: BarChart3 },
    { to: '/history', label: '历史记录', icon: History },
    { to: '/feedback', label: '反馈与调优', icon: MessageSquareWarning },
  ]
  // 解析与切块偏开发者向、且只对当前账号的库生效，单独收进「高级」分组，不占主导航
  const advanced = [
    ...(props.user?.is_readonly ? [] : [{ to: '/chunk-dev', label: '解析与切块', icon: Code2 }]),
  ]
  const config = [
    { to: '/profiles', label: '模型接口', icon: Boxes },
    { to: '/tokens', label: 'API Token', icon: KeyRound },
    { to: '/settings', label: '系统设置', icon: Settings },
    { to: '/teams', label: '团队与权限', icon: Users },
  ]
  const manage = [
    ...(canManageUsers.value ? [{ to: '/users', label: '用户管理', icon: UserCog }] : []),
    ...(canViewAudit.value ? [{ to: '/audit', label: '审计日志', icon: ShieldCheck }] : []),
    ...(props.user?.is_admin
      ? [{ to: '/security', label: '安全', icon: ShieldAlert },
         { to: '/backup', label: '备份与恢复', icon: DatabaseBackup }]
      : []),
  ]
  const out = [
    { title: '', items: workbench },
    { title: '配置', items: config },
  ]
  if (advanced.length) out.push({ title: '高级', items: advanced })
  if (manage.length) out.push({ title: props.user?.is_admin ? '管理员' : '管理', items: manage })
  return out
})

function isActive(path) {
  if (path === '/kbs') return route.path === '/kbs' || route.path.startsWith('/kb/')
  return route.path === path
}
</script>

<style scoped>
.side-nav { padding: 16px 12px; flex: 1; overflow: hidden auto; }
.nav-item {
  display: flex; align-items: center; gap: 12px; padding: 11px 14px; border-radius: 9px;
  color: #aeb5c9; font-weight: 500; margin-bottom: 4px; transition: all .15s; white-space: nowrap;
}
.nav-item:hover { background: rgba(255,255,255,.06); color: #fff; }
.nav-item.active { background: linear-gradient(135deg, #4f46e5, #6366f1); color: #fff; box-shadow: 0 4px 12px rgba(79,70,229,.3); }
.nav-icon { width: 20px; flex-shrink: 0; display: inline-flex; align-items: center; justify-content: center; }
.nav-icon svg { stroke-width: 1.9; }
.nav-label { overflow: hidden; }
.nav-group { font-size: 11px; color: #6b7390; text-transform: uppercase; letter-spacing: 1px; padding: 16px 14px 6px; white-space: nowrap; }

/* 侧栏折叠态（由父级传入 collapsed，只留图标） */
.side-nav.collapsed { padding: 16px 8px; }
.side-nav.collapsed .nav-item { justify-content: center; padding: 11px 0; }
.side-nav.collapsed .nav-label,
.side-nav.collapsed .nav-group { display: none; }
@media (max-width: 860px), (pointer: coarse) {
  /* 移动端抽屉里强制展开文字，并放大触控热区到 46px，忽略手动折叠 */
  .side-nav.collapsed { padding: 16px 12px; }
  .nav-item { min-height: 46px; touch-action: manipulation; }
  .side-nav.collapsed .nav-item { justify-content: flex-start; padding: 11px 14px; }
  .side-nav.collapsed .nav-label,
  .side-nav.collapsed .nav-group { display: revert; }
}
</style>
