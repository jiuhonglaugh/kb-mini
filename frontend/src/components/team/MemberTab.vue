<template>
      <div class="card matrix-entry">
        <div class="me-text">
          <b><ShieldCheck :size="15" /> 权限总览矩阵</b>
          <span class="muted">角色 × 能力对照，一眼看清谁能做什么；判定以后端 permissions.py 为准</span>
        </div>
        <button class="sm primary" type="button" @click="permMatrixOpen = true">查看</button>
      </div>

      <!-- 成员与角色 -->
      <div class="card">
        <div class="section-title">
          <h3>👤 成员与角色 <span class="muted cnt">{{ members.length }}</span></h3>
          <button v-if="canManageTeam" class="sm primary" @click="openAddMember">＋ 添加成员</button>
        </div>
        <div class="table-scroll" v-if="members.length">
          <table class="tight">
            <thead><tr><th>用户</th><th>团队角色</th><th>加入时间</th><th>状态</th><th style="text-align:right">操作</th></tr></thead>
            <tbody>
              <tr v-for="m in members" :key="m.user_id">
                <td>
                  <b>{{ m.username }}</b><span class="muted uid">#{{ m.user_id }}</span>
                  <span v-if="m.user_id === currentTeam.creator_id" class="tag tiny">创建者</span>
                </td>
                <td>
                  <select v-if="canManageTeam && canEditRole(m)" class="mini-select" :value="m.role" @change="changeRole(m, $event.target.value)">
                    <option v-for="r in selectableRoles" :key="r.key" :value="r.key">{{ r.label }}</option>
                  </select>
                  <span v-else class="tag" :class="m.role === 'owner' ? '' : 'amber'">{{ roleLabel(m.role) }}</span>
                </td>
                <td class="muted nowrap">{{ m.joined_at }}</td>
                <td><span class="tag" :class="m.disabled ? 'red' : 'green'">{{ m.disabled ? '已禁用' : '正常' }}</span></td>
                <td style="text-align:right">
                  <button v-if="canManageTeam && canRemoveMember(m)" class="sm danger" @click="removeMember(m)">
                    {{ m.user_id === user.id ? '退出团队' : '移出' }}
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="empty small">暂无成员</div>
        <div class="role-legend">
          <span class="legend-item"><code>所有者</code> 管理成员与建库</span>
          <span class="legend-item"><code>管理员</code> 同上，不能任命 owner</span>
          <span class="legend-item"><code>编辑</code> 可改文档</span>
          <span class="legend-item"><code>只读</code> 按库授权查看</span>
          <span class="hint">能看哪些文档、能否下载，切到「文档权限」页签按树形配置。</span>
        </div>
      </div>

        <PermissionMatrix v-model="permMatrixOpen" />
        <AddMemberModal v-model="addMemberOpen" />
</template>

<script setup>
// 成员与角色页签：权限总览矩阵入口、成员表（角色调整 / 移出）、批量添加成员弹窗
import { ref } from 'vue'
import { ShieldCheck } from 'lucide-vue-next'
import PermissionMatrix from '../PermissionMatrix.vue'
import AddMemberModal from './AddMemberModal.vue'
import { useTeam } from './context'
import { roleLabel } from './shared'

const ctx = useTeam()
const {
  members, currentTeam, canManageTeam, canEditRole, selectableRoles, user,
  changeRole, canRemoveMember, removeMember,
} = ctx
const permMatrixOpen = ref(false)
const addMemberOpen = ref(false)
function openAddMember() { addMemberOpen.value = true }
</script>

<style scoped>
.card { padding: 15px 17px; margin-bottom: 12px; }
.section-title { margin-bottom: 10px; }
.section-title h3 { font-size: 14.5px; }
.cnt { font-size: 12px; font-weight: 500; color: var(--muted); background: var(--line-soft); border-radius: 10px; padding: 0 7px; }
.uid { font-size: 12px; margin-left: 5px; }
.tag.tiny { font-size: 11px; padding: 1px 7px; margin-left: 6px; }
.nowrap { white-space: nowrap; font-size: 12.5px; }
button.sm { padding: 4px 11px; font-size: 12.5px; border-radius: 7px; }
.empty.small { padding: 14px 6px; font-size: 12.5px; color: var(--text-2); text-align: center; }
table.tight td { padding: 9px 8px; font-size: 13px; }
table.tight th { padding: 8px 8px; }
.mini-select { width: auto; min-width: 104px; padding: 4px 24px 4px 8px; font-size: 12.5px; }
.role-legend { margin-top: 10px; padding: 8px 11px; background: var(--line-soft); border-radius: 8px; font-size: 11.5px; color: var(--text-2); display: flex; flex-wrap: wrap; gap: 4px 12px; align-items: center; }
.legend-item { white-space: nowrap; }
.legend-item code { color: var(--primary); background: #fff; padding: 0 5px; border-radius: 4px; font-size: 11px; }
.role-legend .hint { margin: 0; }

/* 权限总览矩阵入口 */
.card.matrix-entry { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 12px 16px; }
.card.matrix-entry .me-text { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.card.matrix-entry .me-text b { display: inline-flex; align-items: center; gap: 6px; font-size: 13.5px; color: var(--text); }
.card.matrix-entry .me-text b svg { color: var(--primary); }
.card.matrix-entry .me-text .muted { font-size: 12px; color: var(--muted); }
.card.matrix-entry button { flex-shrink: 0; min-width: 64px; }
</style>
