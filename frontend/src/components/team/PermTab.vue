<template>
        <div class="card perm-card">
          <div class="section-title">
            <h3>🔒 文档权限</h3>
            <span class="tag tiny">树形批量授权</span>
          </div>
          <p class="hint perm-hint">先选成员，再在下方知识库树勾选文档，设置档位 / 下载开关后批量授权；只显示你有授权权的库。</p>

          <template v-if="manageableKbs.length">
            <div class="perm-controls">
              <div class="perm-block">
                <div class="perm-label">1. 选择成员 <span class="muted">（可多选）</span></div>
                <div class="member-picker">
                  <button
                    v-for="m in members"
                    :key="m.user_id"
                    type="button"
                    class="member-chip"
                    :class="{ on: permUserIds.includes(m.user_id) }"
                    @click="togglePermUser(m.user_id)"
                  >{{ m.username }} <i>{{ roleLabel(m.role) }}</i></button>
                  <span v-if="!members.length" class="hint">暂无成员</span>
                </div>
              </div>
              <div class="perm-block">
                <div class="perm-label">2. 授权选项</div>
                <div class="perm-toolbar">
                  <select v-model="permGrant.level" class="mini-select">
                    <option v-for="l in PERM_LEVELS" :key="l.key" :value="l.key">{{ l.label }}</option>
                  </select>
                  <select v-model="permGrant.download" class="mini-select">
                    <option value="inherit">下载跟随档位</option>
                    <option value="1">允许下载</option>
                    <option value="0">禁止下载</option>
                  </select>
                </div>
                <div class="perm-actions">
                  <span class="muted">已选 {{ permSelectedDocs.length }} 篇文档</span>
                  <div class="spacer"></div>
                  <button class="sm" :disabled="!permSelectedDocs.length || !permUserIds.length || permBusy" @click="revokePermDocs">恢复继承</button>
                  <button class="sm primary" :disabled="!permSelectedDocs.length || !permUserIds.length || permBusy" @click="applyPermDocs">{{ permBusy ? '保存中…' : '批量授权' }}</button>
                </div>
              </div>
            </div>

            <div class="perm-tree-head">
              <div class="perm-label">3. 勾选文档</div>
              <select v-model="permKbFilter" class="mini-select">
                <option value="">全部可授权知识库（{{ manageableKbs.length }}）</option>
                <option v-for="kb in manageableKbs" :key="kb.id" :value="kb.id">{{ kb.name }}</option>
              </select>
            </div>
            <div class="perm-tree">
              <div v-for="node in filteredPermTree" :key="node.kb.id" class="tree-kb">
                <div class="tree-kb-head">
                  <button class="tree-toggle" type="button" @click="toggleKbExpand(node.kb.id)">
                    {{ permExpanded.includes(node.kb.id) ? '▾' : '▸' }}
                  </button>
                  <div class="tree-kb-info">
                    <b>{{ node.kb.name }}</b>
                    <span class="muted">默认 {{ levelLabel(node.kb.default_access) }} · 下载{{ node.kb.default_allow_download ? '允许' : '禁止' }} · {{ node.docs.length }} 篇</span>
                  </div>
                  <label class="tree-check" title="全选本库文档">
                    <input type="checkbox" :checked="kbAllSelected(node)" @change="toggleKbDocs(node, $event.target.checked)" />
                  </label>
                </div>
                <div v-show="permExpanded.includes(node.kb.id)" class="tree-docs">
                  <label v-for="d in node.docs" :key="d.id" class="tree-doc">
                    <input type="checkbox" :checked="permSelectedDocs.includes(d.id)" @change="togglePermDoc(d.id)" />
                    <span class="tree-doc-name" :title="d.filename">{{ d.filename }}</span>
                    <span v-if="docAclTag(d.id)" class="tag tiny acl-tag">{{ docAclTag(d.id) }}</span>
                  </label>
                  <div v-if="!node.docs.length" class="hint tree-empty">该库暂无可授权的已就绪文档</div>
                </div>
              </div>
              <div v-if="!filteredPermTree.length" class="hint tree-empty">该团队暂无知识库</div>
            </div>
            <div v-if="manageableKbs.length < teamKbs.length" class="hint perm-note">
              另有 {{ teamKbs.length - manageableKbs.length }} 个库由其他创建者管理，你无授权权。
            </div>
          </template>
          <div v-else class="empty small">
            {{ teamKbs.length ? '当前团队知识库由创建者管理授权，你无权限设置。' : '团队还没有知识库，建库后可在此设置文档权限。' }}
          </div>
        </div>
</template>

<script setup>
// 文档权限页签：先选成员 → 设档位/下载 → 在知识库树里勾文档批量授权或恢复继承
import { useTeam } from './context'
import { PERM_LEVELS, roleLabel, levelLabel } from './shared'

const ctx = useTeam()
const {
  manageableKbs, teamKbs, members, permUserIds, permGrant, permSelectedDocs, permBusy,
  permKbFilter, filteredPermTree, permExpanded,
  togglePermUser, revokePermDocs, applyPermDocs, toggleKbExpand, kbAllSelected,
  toggleKbDocs, docAclTag, togglePermDoc,
} = ctx
</script>

<style scoped>
.card { padding: 15px 17px; margin-bottom: 12px; }
.tag.tiny { font-size: 11px; padding: 1px 7px; margin-left: 6px; }
.empty.small { padding: 14px 6px; font-size: 12.5px; color: var(--text-2); text-align: center; }
.mini-select { width: auto; min-width: 104px; padding: 4px 24px 4px 8px; font-size: 12.5px; }

.perm-card { min-height: 340px; }
.perm-hint { margin: 0 0 10px; line-height: 1.55; }
.perm-label { font-size: 12px; font-weight: 600; margin-bottom: 6px; }
.member-picker { display: flex; flex-wrap: wrap; gap: 5px; max-height: 110px; overflow-y: auto; padding: 2px 0 8px; }
.member-chip { border: 1px solid var(--line); background: #fff; border-radius: 14px; padding: 2px 9px; font-size: 12px; color: var(--text-2); display: inline-flex; align-items: center; gap: 4px; }
.member-chip i { font-style: normal; font-size: 10.5px; color: var(--muted); }
.member-chip.on { border-color: var(--primary); background: var(--primary-soft); color: var(--primary); }
.member-chip.on i { color: var(--primary); }
.perm-toolbar { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-bottom: 7px; }
.perm-toolbar .mini-select { width: 100%; min-width: 0; }
.perm-actions { display: flex; align-items: center; gap: 6px; margin-bottom: 9px; font-size: 12px; }
.perm-controls { display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr); gap: 12px 24px; margin-bottom: 14px; padding: 12px 14px; background: var(--line-soft); border-radius: 11px; }
.perm-block { min-width: 0; }
.perm-block .member-picker { max-height: 120px; }
.perm-block .perm-toolbar { max-width: 380px; margin-bottom: 9px; }
.perm-block .perm-actions { margin-bottom: 0; flex-wrap: wrap; }
.perm-tree-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 7px; }
.perm-tree-head .perm-label { margin-bottom: 0; }
.perm-tree-head .mini-select { max-width: 280px; }
.perm-tree { border: 1px solid var(--line); border-radius: 10px; padding: 8px; background: var(--line-soft); max-height: 620px; overflow: auto; }
.tree-kb { background: #fff; border: 1px solid var(--line); border-radius: 8px; margin-bottom: 6px; overflow: hidden; }
.tree-kb:last-child { margin-bottom: 0; }
.tree-kb-head { display: flex; align-items: center; gap: 6px; padding: 6px 7px; }
.tree-toggle { width: 20px; height: 20px; padding: 0; border: none; background: transparent; color: var(--text-2); font-size: 13px; flex-shrink: 0; }
.tree-toggle:hover { background: var(--line-soft); transform: none; }
.tree-kb-info { flex: 1; min-width: 0; display: flex; flex-direction: column; line-height: 1.3; }
.tree-kb-info b { font-size: 12.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tree-kb-info .muted { font-size: 10.5px; }
.tree-check input, .tree-doc input { width: 14px; height: 14px; margin: 0; accent-color: var(--primary); flex-shrink: 0; }
.tree-docs { border-top: 1px dashed var(--line); padding: 4px 7px 7px 31px; display: flex; flex-direction: column; gap: 3px; }
.tree-doc { display: flex; align-items: center; gap: 6px; padding: 4px 5px; border-radius: 6px; cursor: pointer; font-size: 12px; }
.tree-doc:hover { background: var(--line-soft); }
.tree-doc-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.acl-tag { font-size: 10px; padding: 0 5px; margin-left: 4px; white-space: nowrap; }
.tree-empty { padding: 8px; text-align: center; }
.perm-note { margin-top: 8px; line-height: 1.5; }

@media (max-width: 1180px) {
  .perm-controls { grid-template-columns: 1fr; }
}
</style>
