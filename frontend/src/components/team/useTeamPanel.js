// 团队面板的共享状态与操作：团队列表/详情缓存、成员与邀请码、团队库、所有权接管、文档权限树。
// 由 TeamPanel.vue 在 setup 中调用一次，并通过 team/context.js 的注入键提供给子页签与弹窗。
import { ref, computed, watch, onMounted, onActivated } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { authState } from '../../store'
import { get, post, put, del, toast, askConfirm } from '../../api'
import {
  TAB_KEYS, TAB_LABELS, ROLES, roleLabel, levelLabel, inviteDead, inviteExpired,
} from './shared'

export function useTeamPanel() {
  const route = useRoute()
  const router = useRouter()
  const activeTab = ref(TAB_KEYS.includes(route.query.tab) ? route.query.tab : 'team')
  function tabLabel(t) {
    return TAB_LABELS[t] || ''
  }
  function setTab(t) {
    activeTab.value = t
  }
  watch(activeTab, (v) => {
    router.replace({ query: { ...route.query, tab: v, team: selectedTeamId.value || undefined } }).catch(() => {})
    if (v === 'perm') ensurePermTree()
  })
  // 组件不再因 URL query 变化而重建，外部跳到 /teams?tab=... 时手动跟随
  watch(() => route.query.tab, (t) => {
    if (t && TAB_KEYS.includes(t) && t !== activeTab.value) activeTab.value = t
  })
  watch(() => route.query.team, (t) => {
    const id = Number(t || 0)
    if (id && id !== selectedTeamId.value && teams.value.some(x => x.id === id)) selectTeam(id)
  })

  const user = computed(() => authState.user || {})
  const isAdmin = computed(() => !!user.value.is_admin)
  const canCreateTeam = computed(() => isAdmin.value || (user.value.capabilities || []).includes('team.create'))

  const teams = ref([])
  const selectedTeamId = ref(null)
  const members = ref([])
  const invites = ref([])
  const teamKbs = ref([])
  const allUsers = ref([])
  const personalKbs = ref([])
  const permUserIds = ref([])
  const permTree = ref([])
  const permExpanded = ref([])
  const permSelectedDocs = ref([])
  const permGrant = ref({ level: 'read', download: '0' })
  const permBusy = ref(false)
  const currentTeam = computed(() => teams.value.find(t => t.id === selectedTeamId.value) || null)
  const manageableKbs = computed(() => teamKbs.value.filter(k => k.effective_access?.can_manage_acl || isAdmin.value))
  const tabs = computed(() => [
    { key: 'team', icon: '🏢', label: '团队管理', count: null },
    { key: 'member', icon: '👤', label: '成员与角色', count: members.value.length },
    { key: 'kb', icon: '▤', label: '团队知识库', count: teamKbs.value.length },
    { key: 'perm', icon: '🔒', label: '文档权限', count: null },
  ])
  // 文档权限页签里的知识库筛选（从「团队知识库」点进来时会自动定位到该库）
  const permKbFilter = ref('')
  const filteredPermTree = computed(() => {
    if (permKbFilter.value === '' || permKbFilter.value === null) return permTree.value
    const id = Number(permKbFilter.value)
    return permTree.value.filter(n => n.kb.id === id)
  })
  function openKbPerm(kb) {
    permKbFilter.value = kb.id
    if (!permExpanded.value.includes(kb.id)) permExpanded.value = [...permExpanded.value, kb.id]
    activeTab.value = 'perm'
  }
  const ownerCount = computed(() => members.value.filter(m => m.role === 'owner').length)
  const canManageTeam = computed(() => isAdmin.value || !!currentTeam.value?.can_manage_members)
  const selectableRoles = computed(() => isAdmin.value ? ROLES : ROLES.filter(r => r.key !== 'owner'))

  function canEditRole(m) {
    if (m.role === 'owner') return isAdmin.value && ownerCount.value > 1
    return true
  }
  function canRemoveMember(m) {
    if (m.role === 'owner') return isAdmin.value && ownerCount.value > 1
    return true
  }

  // ===== 数据加载（缓存 + 按需加载） =====
  // 团队详情缓存：切回看过的团队先秒显缓存，过期再后台静默刷新
  const detailCache = new Map()
  const DETAIL_TTL = 15000
  let permTeamId = null      // 当前权限树属于哪个团队 / 是否已加载
  let permLoading = false
  let lastTeamsAt = 0        // 团队列表上次拉取时间
  function sameJson(a, b) { return JSON.stringify(a) === JSON.stringify(b) }

  function applyDetail(id, d) {
    if (selectedTeamId.value !== id) return
    members.value = d.members
    teamKbs.value = d.kbs
    invites.value = d.invites
  }
  async function fetchTeamDetail(id) {
    const t = teams.value.find(x => x.id === id)
    const canInvite = isAdmin.value || !!t?.can_manage_members
    const [ms, ks, inv] = await Promise.all([
      get(`/api/teams/${id}/members`).then(r => r.items || []).catch(() => []),
      get(`/api/teams/${id}/kbs`).then(r => r.items || []).catch(() => []),
      canInvite ? get(`/api/teams/${id}/invites`).then(r => r.items || []).catch(() => []) : Promise.resolve([]),
    ])
    return { members: ms, kbs: ks, invites: inv, at: Date.now() }
  }

  async function load() {
    try {
      const r = await get('/api/teams?all=true')
      const items = r.items || []
      lastTeamsAt = Date.now()
      if (!sameJson(items, teams.value)) teams.value = items
      const qid = Number(route.query.team || 0)
      if (qid && teams.value.some(t => t.id === qid)) selectedTeamId.value = qid
      if (!teams.value.some(t => t.id === selectedTeamId.value)) {
        selectedTeamId.value = teams.value[0]?.id ?? null
      }
      if (selectedTeamId.value) await loadTeamDetail(selectedTeamId.value, true)
      else { members.value = []; invites.value = []; teamKbs.value = []; detailCache.clear() }
      if (isAdmin.value && !allUsers.value.length) allUsers.value = await get('/api/admin/users').catch(() => [])
    } catch {}
  }

  let booted = false
  let justBooted = false
  onMounted(async () => {
    justBooted = true
    if (booted) return
    booted = true
    await load()
  })
  onActivated(async () => {
    // 首次挂载时 mounted 与 activated 会同时触发，跳过避免重复加载
    if (justBooted) { justBooted = false; return }
    if (!booted) { booted = true; await load(); return }
    // 从其他页返回：短时间内在同页切换不重复请求；过期才安静刷新团队列表 + 按 TTL 刷新当前团队
    if (Date.now() - lastTeamsAt < 20000) return
    try {
      const r = await get('/api/teams?all=true')
      const items = r.items || []
      lastTeamsAt = Date.now()
      if (!sameJson(items, teams.value)) teams.value = items
      if (!items.some(t => t.id === selectedTeamId.value)) {
        selectedTeamId.value = items[0]?.id ?? null
        detailCache.clear()
        if (selectedTeamId.value) await loadTeamDetail(selectedTeamId.value, true)
        else { members.value = []; invites.value = []; teamKbs.value = [] }
      } else {
        await loadTeamDetail(selectedTeamId.value, false)
      }
    } catch {}
  })

  async function selectTeam(id) {
    if (id === selectedTeamId.value) return
    selectedTeamId.value = id
    permKbFilter.value = ''
    permSelectedDocs.value = []
    router.replace({ query: { ...route.query, tab: activeTab.value, team: id } }).catch(() => {})
    await loadTeamDetail(id, false)
  }

  // force=true：操作后强刷（默认）；force=false：优先用缓存（切团队/返回页面时）
  async function loadTeamDetail(id, force = true) {
    const cached = detailCache.get(id)
    if (cached) applyDetail(id, cached)
    else if (selectedTeamId.value === id) { members.value = []; invites.value = []; teamKbs.value = [] }

    if (!force && cached) {
      if (Date.now() - cached.at >= DETAIL_TTL) {
        // 过期：后台静默刷新，不阻塞当前界面
        fetchTeamDetail(id).then(d => {
          detailCache.set(id, d)
          applyDetail(id, d)
          if (selectedTeamId.value === id && activeTab.value === 'perm') ensurePermTree(true)
        }).catch(() => {})
      }
      if (activeTab.value === 'perm') ensurePermTree()
      return
    }

    const d = await fetchTeamDetail(id)
    detailCache.set(id, d)
    applyDetail(id, d)
    if (selectedTeamId.value === id) {
      permSelectedDocs.value = []
      if (activeTab.value === 'perm') {
        permTeamId = null
        ensurePermTree(true)
      }
    }
  }

  // ===== 文档权限树（只在切到「文档权限」页签时按需加载） =====
  async function ensurePermTree(force = false) {
    const teamId = selectedTeamId.value
    if (!teamId) return
    if (!force && permTeamId === teamId) return
    if (permLoading) return
    permLoading = true
    try {
      await loadPermissionTree(teamId)
    } finally {
      permLoading = false
    }
  }
  async function loadPermissionTree(targetId = selectedTeamId.value) {
    // 成员列表变化时过滤已不在团队的选择
    const validIds = new Set(members.value.map(m => m.user_id))
    permUserIds.value = permUserIds.value.filter(id => validIds.has(id))
    permSelectedDocs.value = []
    // 各知识库并行拉取，避免多库时逐个串行等待
    const nodes = await Promise.all(manageableKbs.value.map(async kb => {
      const [docs, aclRes] = await Promise.all([
        get(`/api/kbs/${kb.id}/document-list`).then(r => r || []).catch(() => []),
        get(`/api/kbs/${kb.id}/doc-acl`).then(r => r.items || []).catch(() => []),
      ])
      const aclByDoc = {}
      for (const a of aclRes) {
        (aclByDoc[a.doc_id] ||= []).push(a)
      }
      return { kb, docs, aclByDoc }
    }))
    if (selectedTeamId.value !== targetId) return  // 期间切换了团队，丢弃旧结果
    permTree.value = nodes
    permTeamId = targetId
    const ids = new Set(nodes.map(n => n.kb.id))
    permExpanded.value = permExpanded.value.filter(id => ids.has(id))
    if (!permExpanded.value.length) permExpanded.value = nodes.map(n => n.kb.id)
    if (permKbFilter.value !== '' && !ids.has(Number(permKbFilter.value))) permKbFilter.value = ''
  }
  function togglePermUser(id) {
    permUserIds.value = permUserIds.value.includes(id)
      ? permUserIds.value.filter(x => x !== id)
      : [...permUserIds.value, id]
  }
  function toggleKbExpand(id) {
    permExpanded.value = permExpanded.value.includes(id)
      ? permExpanded.value.filter(x => x !== id)
      : [...permExpanded.value, id]
  }
  function togglePermDoc(id) {
    permSelectedDocs.value = permSelectedDocs.value.includes(id)
      ? permSelectedDocs.value.filter(x => x !== id)
      : [...permSelectedDocs.value, id]
  }
  function kbAllSelected(node) {
    return node.docs.length > 0 && node.docs.every(d => permSelectedDocs.value.includes(d.id))
  }
  function toggleKbDocs(node, checked) {
    const ids = node.docs.map(d => d.id)
    if (checked) {
      permSelectedDocs.value = [...new Set([...permSelectedDocs.value, ...ids])]
    } else {
      permSelectedDocs.value = permSelectedDocs.value.filter(id => !ids.includes(id))
    }
  }
  function docAclTag(docId) {
    if (!permUserIds.value.length) return ''
    for (const node of permTree.value) {
      const list = node.aclByDoc[docId]
      if (!list) continue
      const hit = list.filter(a => permUserIds.value.includes(a.user_id))
      if (!hit.length) return ''
      const levels = [...new Set(hit.map(a => a.access_level))]
      const dl = hit.some(a => a.allow_download === 1)
      const dlBlocked = hit.some(a => a.allow_download === 0)
      return `${levels.map(l => levelLabel(l)).join('/')}${dl ? '·可下载' : dlBlocked ? '·禁下载' : ''}${hit.length > 1 ? ` ×${hit.length}` : ''}`
    }
    return ''
  }
  async function applyPermDocs() {
    if (!permUserIds.value.length || !permSelectedDocs.value.length) return
    permBusy.value = true
    try {
      const dl = permGrant.value.download === 'inherit' ? null : permGrant.value.download === '1'
      for (const uid of permUserIds.value) {
        await post('/api/documents/batch-acl', {
          doc_ids: permSelectedDocs.value,
          user_id: uid,
          access_level: permGrant.value.level,
          allow_download: dl,
        })
      }
      toast(`已为 ${permUserIds.value.length} 位成员设置 ${permSelectedDocs.value.length} 篇文档权限`, 'success')
      permSelectedDocs.value = []
      await loadPermissionTree()
    } catch {}
    finally { permBusy.value = false }
  }
  async function revokePermDocs() {
    if (!permUserIds.value.length || !permSelectedDocs.value.length) return
    if (!await askConfirm(`撤销 ${permUserIds.value.length} 位成员对所选 ${permSelectedDocs.value.length} 篇文档的例外，恢复继承？`, '恢复继承', '确认撤销', false)) return
    permBusy.value = true
    try {
      for (const docId of permSelectedDocs.value) {
        for (const uid of permUserIds.value) {
          await del(`/api/documents/${docId}/acl/${uid}`).catch(() => {})
        }
      }
      toast('已恢复继承', 'success')
      permSelectedDocs.value = []
      await loadPermissionTree()
    } finally { permBusy.value = false }
  }

  // 团队建库开关（仅系统管理员）
  async function toggleAllowKb(val) {
    try {
      await put(`/api/teams/${selectedTeamId.value}`, { allow_kb_create: val })
      await load()
      toast(val ? '已允许本团队创建知识库' : '已关闭本团队创建知识库权限', 'success')
    } catch { await load() }
  }

  // 新建 / 编辑 / 解散团队（表单状态在 TeamEditModal 内）
  async function createTeam(form) {
    try {
      const t = await post('/api/teams', form)
      selectedTeamId.value = t.id
      await load()
      toast('团队已创建，你是团队 owner', 'success')
      return true
    } catch { return false }
  }
  async function saveTeam(form) {
    try {
      await put(`/api/teams/${selectedTeamId.value}`, form)
      await load()
      toast('团队设置已保存', 'success')
      return true
    } catch { return false }
  }
  async function removeTeam() {
    if (!await askConfirm(`解散团队「${currentTeam.value.name}」？需先清空团队下全部知识库，此操作不可恢复。`, '解散团队')) return
    try {
      await del(`/api/teams/${selectedTeamId.value}`)
      selectedTeamId.value = null
      await load()
      toast('团队已解散', 'success')
    } catch {}
  }

  // 邀请码加入；成功或「已在该团队中」返回 true（弹窗据此关闭）
  async function joinTeam(code) {
    try {
      const t = await post('/api/teams/join', { code: code.trim() })
      selectedTeamId.value = t.id
      await load()
      toast(`已加入团队「${t.name}」（只读）`, 'success')
      return true
    } catch (e) {
      if (e?.status === 409 || String(e?.message || '').includes('已在该团队中')) {
        await load()
        return true
      }
      return false
    }
  }

  // 成员角色 / 移出（批量添加成员在 AddMemberModal 内）
  async function changeRole(m, role) {
    if (role === m.role) return
    try {
      await put(`/api/teams/${selectedTeamId.value}/members/${m.user_id}`, { role })
      await loadTeamDetail(selectedTeamId.value)
      toast(`已将 ${m.username} 的角色设为 ${roleLabel(role)}`, 'success')
    } catch { await loadTeamDetail(selectedTeamId.value) }
  }
  async function removeMember(m) {
    const msg = m.user_id === user.value.id
      ? '确认退出该团队？退出后将无法访问团队知识库（个人库不受影响）。'
      : `将 ${m.username} 移出团队？该用户将失去团队知识库访问权限，团队资产不会被删除。`
    if (!await askConfirm(msg, m.user_id === user.value.id ? '退出团队' : '移出成员', '确认', false)) return
    try {
      await del(`/api/teams/${selectedTeamId.value}/members/${m.user_id}`)
      if (m.user_id === user.value.id) { selectedTeamId.value = null; await load() }
      else await loadTeamDetail(selectedTeamId.value)
      toast('已移出团队', 'success')
    } catch {}
  }

  // 邀请码
  async function createInvite() {
    try {
      const r = await post(`/api/teams/${selectedTeamId.value}/invites`, { max_uses: 10, expires_days: 7 })
      await loadTeamDetail(selectedTeamId.value)
      toast(`邀请码已生成：${r.code}（加入后为只读）`, 'success')
    } catch {}
  }
  const hasDeadInvites = computed(() => invites.value.some(inviteDead))
  const validInviteCount = computed(() => invites.value.filter(iv => !inviteDead(iv)).length)

  async function revokeInvite(iv) {
    if (!await askConfirm('撤销该邀请码？撤销后立即失效，记录仍保留在列表里（可再删除）。已加入的成员不受影响。', '撤销邀请码', '确认撤销', false)) return
    try {
      await post(`/api/teams/${selectedTeamId.value}/invites/${iv.id}/revoke`, {})
      await loadTeamDetail(selectedTeamId.value)
      toast('邀请码已撤销', 'success')
    } catch {}
  }
  async function deleteInvite(iv) {
    const tail = inviteDead(iv) ? '这条已失效。' : '该码仍在有效期内，删除后立即作废。'
    if (!await askConfirm(`删除邀请码 ${iv.code}？${tail}已加入的成员不受影响，此操作不可恢复。`, '删除邀请码', '确认删除', true)) return
    try {
      await del(`/api/teams/${selectedTeamId.value}/invites/${iv.id}`)
      await loadTeamDetail(selectedTeamId.value)
      toast('邀请码已删除', 'success')
    } catch {}
  }
  async function purgeInvites() {
    const dead = invites.value.filter(inviteDead).length
    if (!dead) { toast('没有已失效的邀请码', 'info'); return }
    if (!await askConfirm(`清理 ${dead} 条已失效的邀请码（已撤销 / 已过期 / 已用完）？仍有效的邀请码会保留，删除不可恢复。`, '清理已失效邀请码', '确认清理', true)) return
    try {
      const r = await post(`/api/teams/${selectedTeamId.value}/invites/purge`, {})
      await loadTeamDetail(selectedTeamId.value)
      toast(`已清理 ${r.deleted ?? dead} 条失效邀请码`, 'success')
    } catch {}
  }
  async function copyCode(code) {
    try { await navigator.clipboard.writeText(code); toast('邀请码已复制', 'success') }
    catch { toast('邀请码：' + code, 'info') }
  }

  // 个人库转入（弹窗里选库）
  async function loadPersonalKbs() {
    personalKbs.value = await get('/api/kbs').then(r => (r || []).filter(k => !k.team_id)).catch(() => [])
  }
  async function importKb(kbId) {
    if (!kbId) return false
    if (!await askConfirm(`确认将该个人知识库转入「${currentTeam.value.name}」？文档原样保留，按团队默认档位（${levelLabel(currentTeam.value.default_kb_access)}）开放，下载默认禁止。`, '转入团队', '确认转入', false)) return false
    try {
      const r = await post(`/api/teams/${selectedTeamId.value}/kbs/${kbId}/import`, {})
      await load()
      toast(`知识库已转入团队，成员默认权限：${levelLabel(r.default_access)}`, 'success')
      return true
    } catch { return false }
  }

  // 新建团队库（弹窗里填表单）& 所有权接管（弹窗里选人）
  async function createTeamKb(f) {
    try {
      const payload = {
        name: f.name, description: f.description, embed_profile_id: f.embed_profile_id,
        default_access: f.default_access, default_allow_download: f.default_allow_download,
        team_id: selectedTeamId.value, visibility: 'team',
      }
      if (f.rerank_profile_id) payload.rerank_profile_id = f.rerank_profile_id
      if (f.rerank_candidate_multiplier !== '' && f.rerank_candidate_multiplier !== null && Number(f.rerank_candidate_multiplier) > 0) {
        payload.rerank_candidate_multiplier = Number(f.rerank_candidate_multiplier)
      }
      if (f.rerank_min_score !== '' && f.rerank_min_score !== null && Number(f.rerank_min_score) >= 0) {
        payload.rerank_min_score = Number(f.rerank_min_score)
      }
      await post('/api/kbs', payload)
      await load()
      toast('团队知识库已创建，你是该库授权人', 'success')
      return true
    } catch { return false }
  }
  async function doTransfer(kb, toUserId, reason) {
    try {
      await post(`/api/kbs/${kb.id}/ownership`, {
        to_user_id: toUserId, reason,
      })
      await loadTeamDetail(selectedTeamId.value)
      toast('知识库授权权已转移', 'success')
      return true
    } catch { return false }
  }

  return {
    activeTab, setTab, tabLabel,
    user, isAdmin, canCreateTeam, canManageTeam, selectableRoles, canEditRole, canRemoveMember,
    teams, selectedTeamId, currentTeam, members, invites, teamKbs, allUsers, personalKbs,
    ownerCount, manageableKbs, tabs, hasDeadInvites, validInviteCount,
    permUserIds, permTree, permExpanded, permSelectedDocs, permGrant, permBusy, permKbFilter, filteredPermTree,
    load, selectTeam, loadTeamDetail, toggleAllowKb, createTeam, saveTeam, removeTeam, joinTeam,
    changeRole, removeMember,
    createInvite, revokeInvite, deleteInvite, purgeInvites, copyCode, inviteDead, inviteExpired,
    loadPersonalKbs, importKb, createTeamKb, doTransfer, openKbPerm,
    ensurePermTree, loadPermissionTree, togglePermUser, toggleKbExpand, togglePermDoc,
    kbAllSelected, toggleKbDocs, docAclTag, applyPermDocs, revokePermDocs,
  }
}
