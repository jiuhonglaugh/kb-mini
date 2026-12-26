<template>
  <div class="tp">
    <!-- 左侧：团队列表 -->
    <aside class="side card">
      <div class="side-head">
        <h3 class="side-title">🏢 我的团队 <span class="muted cnt">{{ teams.length }}</span></h3>
        <div class="row" style="gap:6px">
          <button class="sm" @click="joinModal = true" title="凭邀请码加入团队">加入</button>
          <button class="sm primary" v-if="canCreateTeam" @click="openCreate">＋ 新建</button>
        </div>
      </div>
      <div v-if="teams.length" class="team-list">
        <button v-for="t in teams" :key="t.id" class="team-item" :class="{ active: selectedTeamId === t.id }" @click="selectTeam(t.id)">
          <div class="ti-top">
            <b>{{ t.name }}</b>
            <span class="tag tiny" :class="t.my_role === 'owner' ? '' : 'amber'">{{ roleLabel(t.my_role) }}</span>
          </div>
          <div class="ti-sub">
            {{ t.member_count }} 人 · {{ t.kb_count }} 库
            <span v-if="!t.allow_kb_create" class="stopped">· 停建库</span>
          </div>
        </button>
      </div>
      <div v-else class="empty small">
        <div>还没有团队</div>
        <div class="hint">凭邀请码加入已有团队；新建团队需管理员授予「创建团队」权限。</div>
      </div>
      <p class="side-foot">创建者自动成为 owner，可管理成员、邀请加入、建团队库或把个人库转入。</p>
    </aside>

    <!-- 右侧：团队详情 -->
    <section v-if="currentTeam" class="main">
      <div class="card tp-tabs">
        <button
          v-for="t in tabs" :key="t.key" type="button"
          class="tp-tab" :class="{ active: activeTab === t.key }"
          @click="setTab(t.key)"
        >
          <span class="tab-ic">{{ t.icon }}</span>
          <span>{{ t.label }}</span>
          <span v-if="t.count !== null" class="cnt">{{ t.count }}</span>
        </button>
      </div>

      <TeamInfoTab v-if="activeTab === 'team'" @edit-team="openEditTeam" />
      <MemberTab v-else-if="activeTab === 'member'" />
      <KbTab v-else-if="activeTab === 'kb'" @create-kb="openCreateKb" @import-kb="openImport" @transfer-kb="openTransfer" />
      <PermTab v-else-if="activeTab === 'perm'" />
    </section>

    <section v-else class="main card blank">
      <div class="blank-ic">🏢</div>
      <div>选择左侧团队查看{{ tabLabel(activeTab) }}</div>
      <div class="hint">没有团队？凭邀请码加入，或联系管理员开通「创建团队」权限。</div>
    </section>

    <!-- 弹窗 -->
    <TeamEditModal v-model="createModal" mode="create" />
    <TeamEditModal v-model="editModal" mode="edit" />
    <JoinTeamModal v-model="joinModal" />
    <ImportKbModal v-model="importModal" />
    <TransferKbModal :kb="transferKb" @close="transferKb = null" />
    <CreateKbModal v-model="createKbModal" />
  </div>
</template>

<script setup>
// 团队面板外壳：左侧团队列表、顶部页签、四个页签组件与弹窗宿主。
// 数据与操作集中在 team/useTeamPanel.js 的组合式上下文里，通过 provide 给子组件。
import { ref, provide } from 'vue'
import { useTeamPanel } from './team/useTeamPanel'
import { TEAM_KEY } from './team/context'
import { roleLabel } from './team/shared'
import TeamInfoTab from './team/TeamInfoTab.vue'
import MemberTab from './team/MemberTab.vue'
import KbTab from './team/KbTab.vue'
import PermTab from './team/PermTab.vue'
import TeamEditModal from './team/TeamEditModal.vue'
import JoinTeamModal from './team/JoinTeamModal.vue'
import ImportKbModal from './team/ImportKbModal.vue'
import TransferKbModal from './team/TransferKbModal.vue'
import CreateKbModal from './team/CreateKbModal.vue'

const ctx = useTeamPanel()
provide(TEAM_KEY, ctx)
const { teams, selectedTeamId, currentTeam, activeTab, tabs, tabLabel, canCreateTeam, selectTeam, setTab } = ctx

// 弹窗开关与选中项（表单与提交细节在各自弹窗组件内）
const createModal = ref(false)
const editModal = ref(false)
const joinModal = ref(false)
const importModal = ref(false)
const createKbModal = ref(false)
const transferKb = ref(null)
function openCreate() { createModal.value = true }
function openEditTeam() { editModal.value = true }
function openImport() { importModal.value = true }
function openCreateKb() { createKbModal.value = true }
function openTransfer(kb) { transferKb.value = kb }
</script>

<style scoped>
.tp { display: flex; gap: 14px; align-items: flex-start; max-width: 1480px; }
.tp .card { padding: 15px 17px; margin-bottom: 12px; }
.cnt { font-size: 12px; font-weight: 500; color: var(--muted); background: var(--line-soft); border-radius: 10px; padding: 0 7px; }
.tag.tiny { font-size: 11px; padding: 1px 7px; margin-left: 6px; }
button.sm { padding: 4px 11px; font-size: 12.5px; border-radius: 7px; }

/* 左侧团队列表 */
.side { width: 300px; flex-shrink: 0; position: sticky; top: 0; display: flex; flex-direction: column; height: calc(100vh - 152px); min-height: 420px; }
.side-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; gap: 6px; flex-wrap: nowrap; }
.side-head h3, .side-title { font-size: 14px; font-weight: 700; display: flex; align-items: center; gap: 5px; white-space: nowrap; flex-shrink: 0; }
.team-list { display: flex; flex-direction: column; gap: 6px; flex: 1 1 auto; min-height: 0; max-height: none; overflow-y: auto; }
.team-item { display: block; width: 100%; text-align: left; padding: 9px 11px; border: 1px solid var(--line); border-radius: 9px; background: #fff; }
.team-item:hover:not(:disabled) { border-color: var(--primary-2); transform: none; }
.team-item.active { border-color: var(--primary); background: var(--primary-soft); box-shadow: 0 0 0 2px rgba(79,70,229,.1); }
.ti-top { display: flex; justify-content: space-between; align-items: center; gap: 6px; }
.ti-top b { font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ti-top .tag { margin-left: 0; }
.ti-sub { color: var(--muted); font-size: 11.5px; margin-top: 3px; }
.stopped { color: var(--warn); }
.side-foot { margin: 10px 0 0; padding-top: 9px; border-top: 1px dashed var(--line); font-size: 11.5px; color: var(--muted); line-height: 1.55; flex-shrink: 0; }
.empty.small { padding: 14px 6px; font-size: 12.5px; color: var(--text-2); text-align: center; }

/* 右侧详情 */
.main { flex: 1; min-width: 0; }
.blank { text-align: center; padding: 48px 20px; color: var(--text-2); }
.blank-ic { font-size: 28px; margin-bottom: 8px; }

/* 顶部页签 */
.tp .card.tp-tabs { display: flex; gap: 4px; padding: 6px 8px; margin-bottom: 12px; flex-wrap: wrap; position: sticky; top: 0; z-index: 5; }
.tp-tab { display: inline-flex; align-items: center; gap: 6px; border: 0; background: transparent; border-radius: 9px; padding: 8px 15px; font-size: 13px; font-weight: 500; color: var(--text-2); cursor: pointer; transition: background .15s, color .15s; white-space: nowrap; }
.tp-tab:hover { background: var(--line-soft); color: var(--text); }
.tp-tab.active { background: var(--primary-soft); color: var(--primary); font-weight: 650; box-shadow: 0 0 0 1px rgba(79,70,229,.16); }
.tab-ic { font-size: 14px; line-height: 1; }
.tp-tab.active .cnt { background: #fff; color: var(--primary); }

@media (max-width: 1180px) {
  .tp { flex-wrap: wrap; }
  .main { min-width: 520px; }
  .side { height: auto; min-height: 0; position: static; }
  .team-list { max-height: 200px; }
}
@media (max-width: 900px) {
  .tp { flex-direction: column; }
  .side { width: 100%; position: static; height: auto; min-height: 0; }
  .main { min-width: 0; width: 100%; }
  .team-list { max-height: 180px; }
  .tp .card.tp-tabs { position: static; }
}
</style>
