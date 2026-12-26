<template>
      <!-- 团队知识库 -->
      <div class="card">
        <div class="section-title">
          <h3>▤ 团队知识库 <span class="muted cnt">{{ teamKbs.length }}</span></h3>
          <div class="row" style="gap:8px">
            <button v-if="currentTeam.can_create_kb" class="sm" @click="openImport">📥 个人库转入</button>
            <button v-if="currentTeam.can_create_kb" class="sm primary" @click="openCreateTeamKb">＋ 新建团队库</button>
            <span v-if="!currentTeam.can_create_kb" class="hint" style="margin:0">本团队已停用建库，仅管理员可建</span>
          </div>
        </div>
        <div class="table-scroll" v-if="teamKbs.length">
          <table class="tight">
            <thead><tr><th>知识库</th><th>创建者（授权人）</th><th>我的权限</th><th>下载</th><th>文档</th><th style="text-align:right">操作</th></tr></thead>
            <tbody>
              <tr v-for="kb in teamKbs" :key="kb.id">
                <td><router-link :to="`/kb/${kb.id}`" class="kb-link">{{ kb.name }}</router-link></td>
                <td>{{ kb.owner_name || ('#' + kb.owner_id) }}</td>
                <td><span class="tag" :class="kb.effective_access?.can_manage_acl ? '' : 'amber'">{{ levelLabel(kb.effective_access?.level || kb.default_access) }}</span></td>
                <td><span class="tag" :class="kb.effective_access?.allow_download ? 'green' : ''">{{ kb.effective_access?.allow_download ? '允许' : '禁止' }}</span></td>
                <td>{{ kb.doc_count }}</td>
                <td style="text-align:right">
                  <div class="row ops">
                    <router-link :to="`/kb/${kb.id}`" class="btn-link">查看文档</router-link>
                    <button v-if="kb.effective_access?.can_manage_acl || isAdmin" class="sm" @click="openKbPerm(kb)">文档权限</button>
                    <button v-if="isAdmin" class="sm" @click="openTransfer(kb)">接管</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="empty small">还没有团队知识库。新库默认档位 {{ levelLabel(currentTeam.default_kb_access) }}、默认禁止下载，创建后可在「文档权限」页签细化权限。</div>
      </div>

</template>

<script setup>
// 团队知识库页签：团队库列表 + 个人库转入、新建团队库、接管所有权入口
import { useTeam } from './context'
import { levelLabel } from './shared'

const emit = defineEmits(['create-kb', 'import-kb', 'transfer-kb'])
const ctx = useTeam()
const { currentTeam, teamKbs, isAdmin, openKbPerm } = ctx
function openImport() { emit('import-kb') }
function openCreateTeamKb() { emit('create-kb') }
function openTransfer(kb) { emit('transfer-kb', kb) }
</script>

<style scoped>
.card { padding: 15px 17px; margin-bottom: 12px; }
.section-title { margin-bottom: 10px; }
.section-title h3 { font-size: 14.5px; }
.cnt { font-size: 12px; font-weight: 500; color: var(--muted); background: var(--line-soft); border-radius: 10px; padding: 0 7px; }
button.sm { padding: 4px 11px; font-size: 12.5px; border-radius: 7px; }
.empty.small { padding: 14px 6px; font-size: 12.5px; color: var(--text-2); text-align: center; }
table.tight td { padding: 9px 8px; font-size: 13px; }
table.tight th { padding: 8px 8px; }
.ops { justify-content: flex-end; gap: 5px; flex-wrap: nowrap; }
.kb-link { color: var(--primary); font-weight: 600; }
.kb-link:hover { text-decoration: underline; }
.btn-link { font-size: 12.5px; color: var(--primary); border: 1px solid var(--line); border-radius: 7px; padding: 4px 10px; white-space: nowrap; }
.btn-link:hover { background: var(--primary-soft); }
</style>
