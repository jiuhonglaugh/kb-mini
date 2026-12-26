// 团队面板共享常量与纯函数（TeamPanel 外壳、各页签与弹窗共用）
export const TAB_KEYS = ['team', 'member', 'kb', 'perm']

export const TAB_LABELS = {
  team: '团队设置与邀请码',
  member: '成员与角色',
  kb: '团队知识库',
  perm: '文档权限',
}

// 团队模型接口的种类（跳转到「模型接口」页对应的筛选）
export const PROF_KINDS = [
  { id: 'embedding', label: '🧠 向量化' },
  { id: 'qa', label: '💬 问答' },
  { id: 'rerank', label: '🎯 重排' },
]

export const ROLES = [
  { key: 'owner', label: '所有者' },
  { key: 'admin', label: '管理员' },
  { key: 'editor', label: '编辑' },
  { key: 'viewer', label: '只读' },
]

const ROLE_LABELS = {
  owner: '所有者', admin: '管理员', editor: '编辑', contributor: '贡献者',
  viewer: '只读', guest: '访客',
}

const LEVELS = { none: '无权', snippet: '仅片段', read: '只读', edit: '可编辑', manage: '管理' }

export const PERM_LEVELS = [
  { key: 'snippet', label: '仅检索片段' },
  { key: 'read', label: '只读' },
  { key: 'edit', label: '可编辑' },
  { key: 'none', label: '显式拒绝' },
]

export function roleLabel(r) { return ROLE_LABELS[r] || r || '—' }
export function levelLabel(l) { return LEVELS[l] || l || 'read' }

// 邀请码状态：撤销 / 过期 / 用完 都算失效（可按失效清理）
export function nowStr() {
  const d = new Date()
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}
export const inviteExpired = (iv) => !!iv.expires_at && iv.expires_at < nowStr()
export const inviteDead = (iv) => !!iv.revoked || iv.used_count >= iv.max_uses || inviteExpired(iv)
export const inviteStatus = (iv) => iv.revoked ? '已撤销' : iv.used_count >= iv.max_uses ? '已用完' : (inviteExpired(iv) ? '已过期' : '有效')
