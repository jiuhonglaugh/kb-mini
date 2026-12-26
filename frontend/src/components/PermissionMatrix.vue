<template>
  <Teleport to="body">
    <transition name="pmd">
      <div v-if="modelValue" class="pmd-mask" @click.self="close">
        <aside class="pmd-panel" role="dialog" aria-modal="true" aria-label="权限总览矩阵">
          <header class="pmd-head">
            <div class="pmd-head-main">
              <div class="pmd-kicker"><ShieldCheck :size="14" /> 团队与权限 · 角色能力对照</div>
              <h3>权限总览矩阵</h3>
              <p>角色 × 能力对照，一眼看清谁能做什么；判定以后端 permissions.py 为准。</p>
            </div>
            <button class="pmd-close" title="关闭（Esc）" @click="close"><X :size="18" /></button>
          </header>

          <div class="pmd-body">
            <div v-if="me" class="pm-me">
              <span class="me-tag" :class="{ admin: me.is_admin, ro: !me.is_admin && me.is_readonly }">
                {{ me.is_admin ? '我的身份：系统管理员' : (me.is_readonly ? '我的身份：只读用户' : '我的身份：普通用户') }}
              </span>
              <span v-for="c in me.capabilities" :key="c" class="cap-tag">{{ caps[c] || c }}</span>
              <span v-if="me.teams.length" class="me-teams">我的团队：<b v-for="t in me.teams" :key="t.team_id">{{ t.name }}（{{ roleText(t.role) }}）</b></span>
              <span v-else class="me-teams muted">尚未加入任何团队</span>
            </div>

            <div v-if="loading && !loaded" class="pm-loading">加载中…</div>
            <div v-else-if="error" class="pmd-error">
              <AlertCircle :size="20" />
              <div>
                <b>{{ error }}</b>
                <p>请稍后重试，或检查当前账号是否有权限。</p>
              </div>
              <button class="ghost" @click="fetchMatrix">重试</button>
            </div>
            <template v-else-if="loaded">
              <div class="table-scroll">
                <table class="pm-table">
                  <thead>
                    <tr>
                      <th class="col-action">能力 / 操作</th>
                      <th v-for="c in columns" :key="c.key">{{ c.label }}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <template v-for="(r, i) in rows" :key="i">
                      <tr v-if="i === 0 || r.group !== rows[i - 1].group" class="grp-row">
                        <td :colspan="columns.length + 1">{{ r.group }}</td>
                      </tr>
                      <tr>
                        <td class="col-action">
                          <div class="act-text">{{ r.action }}</div>
                          <div v-if="r.note" class="cell-note">{{ r.note }}</div>
                        </td>
                        <td v-for="c in columns" :key="c.key" class="cell" :class="r.values[c.key]" :title="r.values[c.key] === 'cond' ? r.note : ''">
                          <span class="cell-mark">{{ MARK[r.values[c.key]] || '—' }}</span>
                        </td>
                      </tr>
                    </template>
                  </tbody>
                </table>
              </div>
              <div class="pm-legend">
                <span><i class="lg yes">✓</i> 可以</span>
                <span><i class="lg no">—</i> 不可以</span>
                <span><i class="lg owner">仅创建者</i> 仅该资源创建者本人</span>
                <span><i class="lg cond">看条件</i> 需满足备注里的前置条件（悬停单元格看说明）</span>
              </div>
              <ul class="pm-notes"><li v-for="(n, i) in notes" :key="i">{{ n }}</li></ul>
            </template>
          </div>
        </aside>
      </div>
    </transition>
  </Teleport>
</template>

<script setup>
// 权限总览矩阵（右侧抽屉）：懒加载 /api/me/permission-matrix，与审计召回评分抽屉一致的交互
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { ShieldCheck, X, AlertCircle } from 'lucide-vue-next'
import { get } from '../api'

const props = defineProps({ modelValue: { type: Boolean, default: false } })
const emit = defineEmits(['update:modelValue'])

const loading = ref(false)
const loaded = ref(false)
const error = ref('')
const columns = ref([])
const rows = ref([])
const notes = ref([])
const me = ref(null)

const caps = { 'team.create': '可创建团队', 'user.manage': '可管理子用户', 'audit.view': '可查看审计' }
const ROLE = { owner: '所有者', admin: '管理员', editor: '编辑', contributor: '贡献者', viewer: '只读', guest: '访客' }
const MARK = { yes: '✓', no: '—', owner: '仅创建者', cond: '看条件' }

function roleText(r) { return ROLE[r] || r || '成员' }

function close() { emit('update:modelValue', false) }

async function fetchMatrix() {
  loading.value = true
  error.value = ''
  try {
    const r = await get('/api/me/permission-matrix', { silent: true })
    columns.value = r.columns || []
    rows.value = r.rows || []
    notes.value = r.notes || []
    me.value = r.me || null
    loaded.value = true
  } catch (e) {
    error.value = e?.message || '加载权限矩阵失败'
  } finally {
    loading.value = false
  }
}

function onKey(e) {
  if (e.key === 'Escape') close()
}

watch(
  () => props.modelValue,
  (v) => {
    if (v) {
      document.body.style.overflow = 'hidden'
      if (!loaded.value) fetchMatrix()
    } else {
      document.body.style.overflow = ''
    }
  },
  { immediate: true },
)

onMounted(() => { window.addEventListener('keydown', onKey) })
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey)
  document.body.style.overflow = ''
})
</script>

<style scoped>
.pmd-mask {
  position: fixed; inset: 0; z-index: 700;
  background: rgba(18, 20, 34, .46);
  display: flex; justify-content: flex-end;
}
.pmd-panel {
  width: min(960px, 96vw); height: 100%;
  background: #f6f7fb;
  box-shadow: -18px 0 60px rgba(18, 24, 48, .25);
  display: flex; flex-direction: column;
  overflow: hidden;
}
.pmd-head {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 12px;
  padding: 18px 22px 14px;
  background: linear-gradient(135deg, #ffffff 0%, #f4f1ff 100%);
  border-bottom: 1px solid var(--line);
  flex-shrink: 0;
}
.pmd-head-main { display: flex; flex-direction: column; gap: 5px; min-width: 0; }
.pmd-kicker { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 700; color: var(--primary); letter-spacing: .02em; }
.pmd-head h3 { margin: 0; font-size: 17px; font-weight: 700; }
.pmd-head p { margin: 0; font-size: 12.5px; color: var(--text-2); line-height: 1.5; }
.pmd-close {
  width: 32px; height: 32px; padding: 0; flex-shrink: 0;
  display: inline-flex; align-items: center; justify-content: center;
  border: 1px solid var(--line); border-radius: 9px; background: #fff;
  color: var(--text-2); cursor: pointer; transition: all .15s;
}
.pmd-close:hover { color: var(--primary); border-color: var(--primary); background: var(--primary-soft); }
.pmd-body { flex: 1; min-height: 0; overflow-y: auto; padding: 16px 22px 26px; }

.pm-me { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; font-size: 12.5px; padding: 10px 12px; background: #fff; border: 1px solid var(--line); border-radius: 10px; }
.me-tag { padding: 2px 10px; border-radius: 999px; font-weight: 600; font-size: 12px; background: var(--primary-soft); color: var(--primary); }
.me-tag.admin { background: #fff3e6; color: #b45309; }
.me-tag.ro { background: var(--line-soft); color: var(--text-2); }
.cap-tag { padding: 1px 8px; border-radius: 999px; font-size: 11.5px; border: 1px solid var(--line); color: var(--text-2); }
.me-teams { font-size: 12px; color: var(--text-2); }
.me-teams b { font-weight: 600; margin-right: 6px; }
.pm-loading { padding: 40px 0; text-align: center; color: var(--muted); font-size: 13px; }
.pmd-error { display: flex; align-items: center; gap: 12px; padding: 18px; background: #fff; border: 1px solid var(--line); border-radius: 10px; color: var(--text-2); font-size: 12.5px; }
.pmd-error b { color: var(--text); font-size: 13px; }
.pmd-error p { margin: 3px 0 0; color: var(--muted); }
.pmd-error button { margin-left: auto; }

.table-scroll { overflow-x: auto; background: #fff; border: 1px solid var(--line); border-radius: 10px; }
.pm-table { width: 100%; border-collapse: collapse; font-size: 12.5px; min-width: 760px; }
.pm-table th { padding: 9px 8px; font-weight: 600; color: var(--text-2); background: var(--line-soft); text-align: center; white-space: nowrap; border-bottom: 1px solid var(--line); }
.pm-table td { padding: 8px; border-bottom: 1px solid var(--line); vertical-align: top; }
.pm-table tbody tr:last-child td { border-bottom: 0; }
.col-action { text-align: left !important; min-width: 260px; }
.act-text { color: var(--text); font-weight: 500; }
.cell-note { margin-top: 2px; font-size: 11.5px; color: var(--muted); line-height: 1.5; }
.grp-row td { background: var(--bg); font-weight: 700; color: var(--text-2); font-size: 12px; padding: 6px 10px; letter-spacing: .5px; }
.cell { text-align: center; white-space: nowrap; }
.cell-mark { display: inline-block; padding: 1px 7px; border-radius: 6px; font-size: 11.5px; line-height: 1.6; }
.cell.yes .cell-mark { color: #12845c; background: #e7f8f0; font-weight: 700; }
.cell.no .cell-mark { color: #9aa3b5; }
.cell.owner .cell-mark { color: #2f6fed; background: #eef4ff; }
.cell.cond .cell-mark { color: #9a6700; background: #fff6e5; }
.pm-legend { display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 12px; font-size: 11.5px; color: var(--text-2); }
.pm-legend .lg { display: inline-block; font-style: normal; padding: 0 6px; border-radius: 6px; margin-right: 4px; }
.lg.yes { color: #12845c; background: #e7f8f0; font-weight: 700; }
.lg.no { color: #9aa3b5; }
.lg.owner { color: #2f6fed; background: #eef4ff; }
.lg.cond { color: #9a6700; background: #fff6e5; }
.pm-notes { margin: 10px 0 0; padding-left: 18px; font-size: 12px; color: var(--muted); line-height: 1.75; }

.pmd-enter-active, .pmd-leave-active { transition: opacity .2s ease; }
.pmd-enter-active .pmd-panel, .pmd-leave-active .pmd-panel { transition: transform .24s cubic-bezier(.22,.8,.32,1); }
.pmd-enter-from, .pmd-leave-to { opacity: 0; }
.pmd-enter-from .pmd-panel, .pmd-leave-to .pmd-panel { transform: translateX(40px); }

@media (max-width: 640px) {
  .pmd-panel { width: 100vw; }
  .pmd-head { padding: 14px 14px 12px; }
  .pmd-body { padding: 12px 14px 20px; }
}
</style>
