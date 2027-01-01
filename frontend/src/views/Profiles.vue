<template>
  <div class="profiles-page">
    <div class="page-head">
      <h1><Boxes :size="23" class="head-ic" /> 模型接口</h1>
      <p class="t2">统一管理个人与团队的向量化、问答、重排序、OCR 接口：先选「范围」，再选「类型」。</p>
    </div>

    <!-- 筛选条：范围（个人 / 各团队） + 类型 -->
    <div class="card filter-card">
      <div class="f-row">
        <span class="f-k">范围</span>
        <div class="seg">
          <button :class="{ on: scope === 'personal' }" @click="setScope('personal')">👤 个人接口</button>
          <button
            v-for="t in teams"
            :key="t.id"
            :class="{ on: scope === 'team:' + t.id }"
            @click="setScope('team:' + t.id)"
          >🏢 {{ t.name }}</button>
        </div>
        <span v-if="activeTeam" class="f-note" :class="{ warn: !readonly }">
          {{ readonly ? '仅团队 owner / admin 可维护，你可以查看' : '你是该团队 owner / admin，可维护团队接口' }}
        </span>
      </div>
      <div class="f-row">
        <span class="f-k">类型</span>
        <div class="seg">
          <button :class="{ on: kind === 'embedding' }" @click="setKind('embedding')">🧠 向量化</button>
          <button :class="{ on: kind === 'qa' }" @click="setKind('qa')">💬 问答</button>
          <button :class="{ on: kind === 'rerank' }" @click="setKind('rerank')">🎯 重排</button>
          <button :class="{ on: kind === 'ocr' }" @click="setKind('ocr')">🔍 OCR 识别</button>
        </div>
      </div>
      <p v-if="!activeTeam" class="hint f-hint">
        个人接口只对你自己生效，可在「系统设置 → 检索与切块」里指定默认检索参数；团队知识库绑定的是团队的接口（在「团队与权限 → 知识库」里选择）。
      </p>
      <p v-else class="hint f-hint">
        团队共享接口：团队知识库只能绑定团队向量化接口（不再挂在某个人名下）；团队库问答优先走团队问答接口；团队库检索默认走团队重排序接口（未配置则回退粗排）。
      </p>
    </div>

    <div v-if="showMismatch" class="warn-text">
      ⚠ 你有 {{ mismatch }} 个知识库需要重建索引（接口已变更），否则检索结果不准确。请到对应知识库对文档执行「重建」。
    </div>

    <ProfileManager
      v-if="teamsReady"
      :kind="kind"
      :team-id="teamId"
      :readonly="readonly"
    />
  </div>
</template>

<script setup>
// 模型接口统一页：合并原「系统设置」里的三个 ProfileManager 页签与「团队与权限」里的团队接口卡片，
// 通过「范围（个人 / 团队）× 类型（向量化 / 问答 / 重排 / OCR）」筛选，同一个 ProfileManager 组件复用。
import { ref, computed, onActivated, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Boxes } from 'lucide-vue-next'
import { get } from '../api'
import { authState } from '../store'
import ProfileManager from '../components/ProfileManager.vue'

const route = useRoute()
const router = useRouter()

const kinds = ['embedding', 'qa', 'rerank', 'ocr']
const teams = ref([])
const teamsReady = ref(false)
const kind = ref(kinds.includes(String(route.query.kind)) ? String(route.query.kind) : 'embedding')
const scope = ref(String(route.query.scope || 'personal'))
const mismatch = ref(0)

const activeTeam = computed(() => {
  if (!scope.value.startsWith('team:')) return null
  const id = Number(scope.value.slice(5))
  return teams.value.find(t => t.id === id) || null
})
const teamId = computed(() => (activeTeam.value ? activeTeam.value.id : null))
// 团队接口仅 owner/admin/管理员可维护；个人接口始终可维护
const readonly = computed(() => {
  if (!activeTeam.value) return false
  return !(authState.user?.is_admin || activeTeam.value.can_manage_members)
})
const showMismatch = computed(() => kind.value === 'embedding' && !activeTeam.value && mismatch.value > 0)

function setScope(v) {
  scope.value = v
  syncQuery()
}
function setKind(v) {
  kind.value = v
  syncQuery()
}
// 把当前筛选写回地址栏：可分享/刷新保持，也能从团队页直接跳到某个团队的接口
function syncQuery() {
  router.replace({ path: '/profiles', query: { scope: scope.value, kind: kind.value } })
}

let lastLoadAt = 0
async function load(force = false) {
  // 20 秒内重复进入不重复拉团队列表，避免每次激活都触发一轮请求
  if (!force && teamsReady.value && Date.now() - lastLoadAt < 20000) return
  try {
    const r = await get('/api/teams', { silent: true })
    teams.value = r.items || []
  } catch { teams.value = [] }
  lastLoadAt = Date.now()
  teamsReady.value = true
  // 地址栏指定的团队不在列表里（退出团队 / 无权限）→ 回落个人接口
  if (scope.value.startsWith('team:') && !activeTeam.value) scope.value = 'personal'
  if (kind.value === 'embedding' && !scope.value.startsWith('team:')) {
    try { mismatch.value = (await get('/api/admin/settings/mismatch', { silent: true })).mismatch_count || 0 } catch { /* 仅管理员可见 */ }
  }
}

// 同页内通过链接切换（如团队面板「去模型接口维护」）时跟随地址栏
watch(() => route.query, (q) => {
  const s = String(q.scope || 'personal')
  const k = String(q.kind || 'embedding')
  if (s !== scope.value) scope.value = s
  if (kinds.includes(k) && k !== kind.value) kind.value = k
})

onActivated(() => load())
</script>

<style scoped>
.profiles-page { width: 100%; max-width: 1240px; }
.page-head { margin-bottom: 16px; }
.page-head h1 { display: flex; align-items: center; gap: 9px; font-size: 23px; }
.head-ic { color: var(--primary); }
.page-head .t2 { margin-top: 4px; font-size: 13px; color: var(--muted); }
.filter-card { padding: 14px 16px; margin-bottom: 14px; display: flex; flex-direction: column; gap: 10px; }
.f-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.f-k { font-size: 12px; font-weight: 700; color: var(--text-2); min-width: 32px; }
.seg { display: inline-flex; gap: 4px; background: var(--line-soft); border-radius: 9px; padding: 3px; flex-wrap: wrap; }
.seg button { border: none; background: transparent; padding: 5px 11px; font-size: 12.5px; color: var(--muted); border-radius: 7px; cursor: pointer; }
.seg button:hover { color: var(--text); }
.seg button.on { background: #fff; color: var(--primary); font-weight: 600; box-shadow: 0 1px 4px rgba(30, 40, 90, .12); }
.f-note { font-size: 12px; color: var(--ok); }
.f-note.warn { color: var(--warn); }
.f-hint { margin: 0; font-size: 12px; color: var(--muted); line-height: 1.6; }
.warn-text { margin-bottom: 12px; padding: 9px 12px; background: #fff7e6; border: 1px solid #ffd591; border-radius: 8px; color: #a86a00; font-size: 12.5px; }
</style>
