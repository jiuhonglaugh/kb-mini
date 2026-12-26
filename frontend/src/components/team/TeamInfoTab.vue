<template>
      <div class="card head-card">
        <div class="head-top">
          <div class="head-info">
            <div class="head-title">
              <h2>{{ currentTeam.name }}</h2>
              <span class="tag">{{ roleLabel(currentTeam.my_role) }}</span>
            </div>
            <div class="head-desc">{{ currentTeam.description || '暂无描述' }}</div>
          </div>
          <div class="row" style="gap:8px">
            <button v-if="canManageTeam" class="sm" @click="openEditTeam">团队设置</button>
            <button v-if="isAdmin && !currentTeam.kb_count" class="sm danger" @click="removeTeam">解散</button>
          </div>
        </div>
        <div class="kb-switch">
          <div class="ks-text">
            <b>允许本团队创建知识库</b>
            <span class="muted">关闭后只有系统管理员能在本团队建库/转入；由系统管理员设置</span>
          </div>
          <label v-if="isAdmin" class="switch" :title="currentTeam.allow_kb_create ? '点击关闭' : '点击开启'">
            <input type="checkbox" :checked="currentTeam.allow_kb_create" @change="toggleAllowKb($event.target.checked)" />
            <span class="slider"></span>
          </label>
          <span v-else class="tag" :class="currentTeam.allow_kb_create ? 'green' : 'amber'">
            {{ currentTeam.allow_kb_create ? '已开启' : '已关闭' }}
          </span>
        </div>
      </div>

      <div class="card ov-card">
        <div class="ov-grid">
          <button class="ov-item" type="button" @click="setTab('member')">
            <span class="ov-ic">👤</span>
            <span class="ov-txt"><b class="ov-num">{{ members.length }}</b><span class="ov-lb">团队成员（{{ ownerCount }} 位所有者）</span></span>
            <span class="ov-go">查看成员 →</span>
          </button>
          <button class="ov-item" type="button" @click="setTab('kb')">
            <span class="ov-ic">▤</span>
            <span class="ov-txt"><b class="ov-num">{{ teamKbs.length }}</b><span class="ov-lb">团队知识库</span></span>
            <span class="ov-go">查看知识库 →</span>
          </button>
          <div class="ov-item static">
            <span class="ov-ic">✉️</span>
            <span class="ov-txt"><b class="ov-num">{{ validInviteCount }}</b><span class="ov-lb">有效邀请码{{ canManageTeam ? ' · 可在下方管理' : '' }}</span></span>
          </div>
        </div>
      </div>

      <!-- 邀请码 -->
      <div class="card" v-if="canManageTeam">
        <div class="section-title">
          <h3>✉️ 邀请码 <span class="muted cnt">{{ invites.length }}</span></h3>
          <div class="row" style="gap:8px">
            <button v-if="hasDeadInvites" class="sm" @click="purgeInvites" title="一次删掉已撤销 / 已过期 / 已用完的邀请码">清理已失效</button>
            <button class="sm" @click="createInvite">＋ 生成邀请码</button>
          </div>
        </div>
        <p class="hint" style="margin:-4px 0 10px">凭邀请码加入的成员固定为只读，加入后可在成员表中调整角色；重复加入不消耗次数。失效的邀请码可单条「删除」，或点「清理已失效」批量清掉。</p>
        <div class="table-scroll" v-if="invites.length">
          <table class="tight">
            <thead><tr><th>邀请码</th><th>已用 / 上限</th><th>过期时间</th><th>状态</th><th style="text-align:right">操作</th></tr></thead>
            <tbody>
              <tr v-for="iv in invites" :key="iv.id">
                <td><code class="invite-code">{{ iv.code }}</code></td>
                <td>{{ iv.used_count }} / {{ iv.max_uses }}</td>
                <td class="muted nowrap">{{ iv.expires_at }}</td>
                <td><span class="tag" :class="inviteDead(iv) ? 'red' : 'green'">{{ inviteStatus(iv) }}</span></td>
                <td style="text-align:right">
                  <div class="row ops">
                    <button class="sm" @click="copyCode(iv.code)">复制</button>
                    <button v-if="!iv.revoked && !inviteExpired(iv)" class="sm" @click="revokeInvite(iv)" title="立即失效，记录保留">撤销</button>
                    <button class="sm danger" @click="deleteInvite(iv)" title="从列表永久删除这条邀请码">删除</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="empty small">暂无邀请码</div>
      </div>

      <!-- 团队模型接口：统一在「模型接口」页维护（按 个人/团队 × 向量化/问答/重排 筛选），这里只留入口 -->
      <div class="card">
        <div class="section-title">
          <h3>⚙️ 团队模型接口</h3>
          <router-link :to="{ path: '/profiles', query: { scope: 'team:' + currentTeam.id, kind: 'embedding' } }" class="btn-link">去「模型接口」管理 →</router-link>
        </div>
        <p class="hint" style="margin:0 0 10px">
          团队共享接口：团队知识库只能绑定团队向量化接口（不再挂在某个人名下）；团队库问答优先走团队问答接口；团队库检索默认走团队重排序接口（未配置则回退粗排）。
          <template v-if="canManageTeam">由团队 owner/admin 维护。</template>
          <template v-else>仅团队 owner/admin 可维护，你可以查看。</template>
        </p>
        <div class="row" style="gap:14px;flex-wrap:wrap">
          <router-link
            v-for="k in profKinds"
            :key="k.id"
            :to="{ path: '/profiles', query: { scope: 'team:' + currentTeam.id, kind: k.id } }"
            class="btn-link"
          >{{ k.label }}接口</router-link>
        </div>
      </div>
</template>

<script setup>
// 团队管理页签：团队信息头、概览数字、邀请码、团队模型接口入口
import { useTeam } from './context'
import { PROF_KINDS, roleLabel, inviteDead, inviteExpired, inviteStatus } from './shared'

const emit = defineEmits(['edit-team'])
const ctx = useTeam()
const {
  currentTeam, isAdmin, canManageTeam, members, ownerCount, teamKbs,
  validInviteCount, invites, hasDeadInvites,
  toggleAllowKb, removeTeam, createInvite, purgeInvites, revokeInvite, deleteInvite, copyCode, setTab,
} = ctx
const profKinds = PROF_KINDS
function openEditTeam() { emit('edit-team') }
</script>

<style scoped>
.card { padding: 15px 17px; margin-bottom: 12px; }
.section-title { margin-bottom: 10px; }
.section-title h3 { font-size: 14.5px; }
.cnt { font-size: 12px; font-weight: 500; color: var(--muted); background: var(--line-soft); border-radius: 10px; padding: 0 7px; }
.tag.tiny { font-size: 11px; padding: 1px 7px; margin-left: 6px; }
.nowrap { white-space: nowrap; font-size: 12.5px; }
button.sm { padding: 4px 11px; font-size: 12.5px; border-radius: 7px; }
.empty.small { padding: 14px 6px; font-size: 12.5px; color: var(--text-2); text-align: center; }

/* 团队信息头 */
.head-card { padding-bottom: 12px; }
.head-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.head-title { display: flex; align-items: center; gap: 8px; }
.head-title h2 { font-size: 17px; font-weight: 700; margin: 0; }
.head-desc { color: var(--text-2); font-size: 12.5px; margin-top: 5px; }
.kb-switch { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-top: 12px; padding-top: 10px; border-top: 1px dashed var(--line); }
.ks-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.ks-text b { font-size: 13px; font-weight: 600; }
.ks-text .muted { font-size: 11.5px; }
.switch { position: relative; display: inline-block; width: 38px; height: 21px; flex-shrink: 0; cursor: pointer; }
.switch input { opacity: 0; width: 0; height: 0; }
.slider { position: absolute; inset: 0; background: #cfd5e2; border-radius: 20px; transition: .18s; }
.slider::before { content: ''; position: absolute; width: 15px; height: 15px; left: 3px; top: 3px; background: #fff; border-radius: 50%; transition: .18s; }
.switch input:checked + .slider { background: var(--primary); }
.switch input:checked + .slider::before { transform: translateX(17px); }

table.tight td { padding: 9px 8px; font-size: 13px; }
table.tight th { padding: 8px 8px; }
.ops { justify-content: flex-end; gap: 5px; flex-wrap: nowrap; }
.invite-code { font-size: 12px; background: var(--line-soft); padding: 2px 7px; border-radius: 5px; }
.btn-link { font-size: 12.5px; color: var(--primary); border: 1px solid var(--line); border-radius: 7px; padding: 4px 10px; white-space: nowrap; }
.btn-link:hover { background: var(--primary-soft); }

/* 概览数字 */
.card.ov-card { padding: 12px 14px; }
.ov-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.ov-item { display: flex; align-items: center; gap: 11px; padding: 12px 14px; border: 1px solid var(--line); border-radius: 11px; background: #fff; text-align: left; transition: border-color .15s, background .15s; min-width: 0; }
button.ov-item { cursor: pointer; }
button.ov-item:hover { border-color: var(--primary-2); background: var(--primary-soft); transform: none; }
.ov-item.static { background: var(--line-soft); border-style: dashed; }
.ov-ic { width: 36px; height: 36px; display: inline-flex; align-items: center; justify-content: center; border-radius: 10px; background: var(--primary-soft); font-size: 17px; flex-shrink: 0; }
.ov-item.static .ov-ic { background: #fff; }
.ov-txt { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.ov-num { font-size: 20px; font-weight: 700; color: var(--text); line-height: 1.1; }
.ov-lb { font-size: 11.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ov-go { margin-left: auto; font-size: 11.5px; color: var(--primary); white-space: nowrap; flex-shrink: 0; }

@media (max-width: 1180px) {
  .ov-grid { grid-template-columns: 1fr; }
  .ov-item.static { display: none; }
}
</style>
