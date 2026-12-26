<template>
      <aside class="card method-panel parse-method-panel">
        <div class="section-title mp-title">
          <h3><FileStack :size="16" class="sec-ic" /> 解析方法 <span class="mp-count">{{ scopedParseMethods.length }}</span></h3>
          <div class="mp-io">
            <button class="io-btn" title="导出解析方法 / 分组" @click="openParseExport"><Download :size="14" /> 导出</button>
            <button v-if="!scopeIsTeam" class="io-btn" title="导入解析方法 / 分组（仅个人范围）" @click="openParseImport"><Upload :size="14" /> 导入</button>
          </div>
        </div>
        <div class="add-row">
          <button v-if="canCreateInScope" class="primary add-btn" @click="addParseMethod"><Plus :size="15" /> {{ scopeIsTeam ? '新增团队共享解析' : '新增解析' }}</button>
          <button v-if="!scopeIsTeam" class="ghost add-group-btn" @click="addParseGroup"><Layers3 :size="15" /> 新建分组</button>
        </div>
        <div class="filter-bar">
          <div class="search-wrap">
            <Search :size="14" class="search-ic" />
            <input v-model="parseSearchName" class="search-input" placeholder="搜索解析方法…" />
          </div>
        </div>
        <div class="method-list">
          <div v-if="!parseRenderSections.length" class="mp-empty">没有解析方法</div>
          <!-- 分区：未分组 → 各自定义分组 → 内置，均可折叠 -->
          <div v-for="sec in parseRenderSections" :key="sec.key" class="group-block"
            :class="{ 'is-builtin': sec.kind === 'builtin' }">
            <div class="group-head" @click="toggleParseGroup(sec.key)">
              <span class="gh-left">
                <ChevronRight :size="14" class="gh-chev" :class="{ rot: !parseIsGroupCollapsed(sec.key) }" />
                <ShieldCheck v-if="sec.kind === 'builtin'" :size="14" class="gh-badge" />
                <Layers3 v-else :size="14" class="gh-badge gh-badge-custom" />
                <template v-if="editingParseGroupId === sec.key">
                  <input v-model="editingParseGroupName" class="gi-name-input"
                    @click.stop @keydown.enter="commitParseGroupName(sec.group)" @blur="commitParseGroupName(sec.group)"
                    @keydown.esc="editingParseGroupId = ''" />
                </template>
                <span v-else class="gh-label" :title="sec.kind === 'custom' ? '双击重命名分组' : ''"
                  @dblclick.stop="sec.kind === 'custom' && startEditParseGroup(sec.group)">{{ sec.label }}</span>
                <span class="gh-count">{{ sec.methods.length }}</span>
              </span>
              <span class="gh-right" @click.stop>
                <template v-if="sec.kind === 'custom'">
                  <button class="gh-icon" title="重命名" @click="startEditParseGroup(sec.group)"><Pencil :size="12" /></button>
                  <button v-if="parseGroupRealCount(sec.group.id) === 0" class="mi-btn danger" title="删除空分组"
                    @click="requestDeleteParseGroup(sec.group)"><Trash2 :size="12" /> 删除</button>
                  <button v-else class="mi-btn danger" :disabled="true"
                    :title="`分组非空（${parseGroupRealCount(sec.group.id)} 个方法），请先移出后再删除`"><Trash2 :size="12" /> 删除</button>
                </template>
                <span v-else-if="sec.kind === 'builtin'" class="gh-hint">只读模板</span>
                <span v-else class="gh-hint">未归类的方法</span>
              </span>
            </div>

            <div v-if="!parseIsGroupCollapsed(sec.key)" class="group-body">
              <div v-for="m in sec.methods" :key="m.id" class="method-item"
                :class="{ active: m.id === parseActiveId, 'builtin-item': m.builtin, 'default-item': m.isDefault }">
                <div class="mi-top">
                  <template v-if="editingParseId === m.id">
                    <input v-model="editingParseName" class="mi-name-input"
                      @keydown.enter="commitParseName(m)" @blur="commitParseName(m)"
                      @keydown.esc="editingParseId = ''" />
                  </template>
                  <template v-else>
                    <span class="mi-name" :title="(m.builtin || !canEditMethod(m)) ? '' : '双击重命名'"
                      @dblclick="(m.builtin || !canEditMethod(m)) ? null : startEditParseName(m)">{{ m.name }}</span>
                    <span v-if="m.builtin" class="tag-builtin">★ 内置</span>
                    <span v-else-if="m.isDefault" class="tag-default">★ 默认</span>
                    <span v-if="!m.builtin && m.teamId" class="tag-team">团队 · {{ m.teamName || ('#' + m.teamId) }}</span>
                    <span v-if="m.id === parseActiveId" class="tag-dev">{{ m.builtin ? '查看中' : '开发中' }}</span>
                  </template>
                </div>
                <div class="mi-types" title="点击编辑绑定的文件类型">
                  <button v-if="!m.builtin && canEditMethod(m)" class="type-edit-trigger" @click="openParseTypeEdit(m)">
                    <span v-for="t in m.types" :key="t" class="type-chip">{{ t }}</span>
                    <span v-if="!m.types || !m.types.length" class="type-none">+ 设置支持类型（全部）</span>
                    <Pencil :size="11" class="te-pencil" />
                  </button>
                  <template v-else>
                    <span v-for="t in m.types" :key="t" class="type-chip">{{ t }}</span>
                  </template>
                </div>
                <div v-if="parseTypeEditId === m.id && !m.builtin" class="mi-type-editor">
                  <div class="mte-toolbar">
                    <span>绑定的文件类型（单选）</span>
                    <button @click="setParseMethodType(m, '')">全部类型</button>
                  </div>
                  <div class="mte-grid">
                    <button v-for="t in ALL_TYPES" :key="t" class="mte-opt"
                      :class="{ checked: (m.types || []).includes(t) }" @click="setParseMethodType(m, t)">
                      <span class="cbox"><Check :size="11" :stroke-width="3" v-if="(m.types || []).includes(t)" /></span>
                      {{ t }}
                    </button>
                  </div>
                  <div class="mte-foot"><span>一个解析绑定一种类型；不绑定则支持全部</span><button class="mte-done" @click="parseTypeEditId = ''">完成</button></div>
                </div>
                <div class="mi-actions">
                  <button class="mi-btn primary" @click="selectParseMethod(m)" :disabled="m.id === parseActiveId">
                    <Wrench :size="12" /> {{ m.builtin ? '查看' : '开发' }}
                  </button>
                  <span v-if="!m.builtin && !canEditMethod(m)" class="mi-ro" title="团队共享方法仅团队所有者 / 管理员 / 创建者可改"><LockKeyhole :size="12" /> 只读</span>
                  <template v-if="!m.builtin && canEditMethod(m)">
                    <button class="mi-btn" :class="{ 'is-default': m.isDefault }" @click="setParseDefault(m)" :title="m.isDefault ? '点击取消默认' : '设为新建知识库的默认解析方法'">
                      <Star :size="12" /> {{ m.isDefault ? '取消默认' : '设默认' }}
                    </button>
                    <button class="mi-btn" @click="parseMoveMenuId = parseMoveMenuId === m.id ? '' : m.id">
                      <Layers3 :size="12" /> 移动
                    </button>
                    <button class="mi-btn danger" @click="requestDeleteParseMethod(m)"><Trash2 :size="12" /> 删除</button>
                  </template>
                </div>
                <div v-if="parseMoveMenuId === m.id && !m.builtin" class="move-menu">
                  <div class="mm-title">移动到分组</div>
                  <button class="mm-opt" :class="{ cur: !m.groupId }" @click="moveParseMethod(m, '')">
                    <span>未分组</span><Check v-if="!m.groupId" :size="12" />
                  </button>
                  <button v-for="g in parseGroups" :key="g.id" class="mm-opt" :class="{ cur: m.groupId === g.id }"
                    @click="moveParseMethod(m, g.id)">
                    <span>{{ g.name }}</span><Check v-if="m.groupId === g.id" :size="12" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
        <div class="pm-foot">解析代码保存在服务端，刷新与切换菜单都不丢失，并可用于知识库入库解析。</div>
      </aside>
</template>

<script setup>
import { inject } from 'vue'
import { Layers3, FileStack, Plus, Search, ChevronRight, Wrench, Trash2, Check, ShieldCheck, Pencil, LockKeyhole, Download, Upload, Star } from 'lucide-vue-next'
import { ALL_TYPES } from '../../filetypes'
import { CHUNKDEV_KEY } from './context'

const d = inject(CHUNKDEV_KEY)
const { addParseGroup, addParseMethod, canCreateInScope, canEditMethod, commitParseGroupName, commitParseName,
  editingParseGroupId, editingParseGroupName, editingParseId, editingParseName, methods, moveParseMethod,
  openParseExport, openParseImport, openParseTypeEdit, parseActiveId, parseGroupRealCount, parseGroups,
  parseIsGroupCollapsed, parseMoveMenuId, parseRenderSections, parseSearchName, parseTypeEditId, requestDeleteParseGroup,
  requestDeleteParseMethod, scopeIsTeam, scopedParseMethods, selectParseMethod, setParseDefault, setParseMethodType,
  startEditParseGroup, startEditParseName, toggleParseGroup } = d
</script>

<style scoped>
.pm-foot { margin-top: 10px; font-size: 11.5px; color: var(--muted); line-height: 1.5; }
.section-title h3 { font-size: 14px; display: flex; align-items: center; gap: 7px; }
.method-panel { display: flex; flex-direction: column; min-height: 0; padding: 14px; }
.mp-title { margin-bottom: 11px; }
.mp-count { background: var(--line-soft); color: var(--muted); border-radius: 20px; padding: 1px 8px; font-size: 12px; margin-left: 2px; }
.add-row { display: flex; gap: 8px; margin-bottom: 11px; flex-shrink: 0; }
.add-btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; flex: 1; margin-bottom: 0; }
.add-group-btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; flex: 1; }
.filter-bar { display: flex; flex-direction: column; gap: 8px; margin-bottom: 10px; flex-shrink: 0; position: relative; z-index: 70; }
.search-wrap { position: relative; }
.search-ic { position: absolute; left: 10px; top: 50%; transform: translateY(-50%); color: var(--muted); }
.search-input { width: 100%; padding: 8px 10px 8px 31px; border: 1px solid var(--line); border-radius: 8px; font-size: 13px; outline: none; background: var(--bg); color: var(--text); box-sizing: border-box; }
.search-input:focus { border-color: var(--primary); }
.cbox { width: 16px; height: 16px; border-radius: 4px; border: 1.5px solid var(--line); display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; background: var(--card-bg, #fff); color: #fff; transition: all .12s; }
.method-list { flex: 1; min-height: 0; overflow: auto; display: flex; flex-direction: column; gap: 9px; padding-right: 2px; }
.mp-empty { color: var(--muted); font-size: 13px; text-align: center; padding: 30px 0; }
.group-block { flex-shrink: 0; }
.group-block.is-builtin { border-top: 1px dashed var(--line); padding-top: 10px; margin-top: 2px; }
.group-head { width: 100%; display: flex; align-items: center; justify-content: space-between; gap: 6px; border: 1px solid var(--line); background: var(--line-soft); border-radius: 9px; padding: 8px 10px; cursor: pointer; color: var(--text-2); box-sizing: border-box; }
.group-head:hover { border-color: var(--primary); }
.gh-left { display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; font-weight: 600; min-width: 0; }
.gh-badge { color: #4f46e5; flex-shrink: 0; }
.gh-badge-custom { color: var(--primary); }
.gh-chev { transition: transform .16s; color: var(--muted); flex-shrink: 0; }
.gh-chev.rot { transform: rotate(90deg); }
.gh-label { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.gh-count { background: #eef2ff; color: #4f46e5; border-radius: 20px; padding: 0 7px; font-size: 11px; font-weight: 600; flex-shrink: 0; }
.gh-right { display: inline-flex; align-items: center; gap: 3px; flex-shrink: 0; }
.gh-hint { font-size: 10.5px; color: var(--muted); }
.gh-icon { width: 22px; height: 22px; display: inline-flex; align-items: center; justify-content: center; border: none; background: transparent; color: var(--muted); border-radius: 5px; cursor: pointer; }
.gh-icon:hover { background: var(--line); color: var(--text); }
.gh-icon.danger:hover { background: #fdeaea; color: #d14343; }
.gh-icon.disabled, .gh-icon.disabled:hover { opacity: .38; cursor: not-allowed; background: transparent; color: var(--muted); }
.gi-name-input { font-size: 12.5px; font-weight: 600; padding: 2px 6px; border: 1px solid var(--primary); border-radius: 6px; outline: none; background: var(--card-bg, #fff); color: var(--text); width: 120px; }
.group-body { display: flex; flex-direction: column; gap: 8px; margin-top: 8px; }
.method-item.builtin-item { background: linear-gradient(135deg, rgba(245,166,35,.08), rgba(245,166,35,.02)); border-color: #f0d9a8; border-left: 3px solid #f0a51c; }
.method-item.builtin-item.active { border-color: #f0a51c; box-shadow: 0 0 0 1px rgba(240,165,28,.3); }
.method-item.default-item { background: linear-gradient(135deg, rgba(245,166,35,.09), rgba(245,166,35,.02)); border-color: #f0d9a8; border-left: 3px solid #f0a51c; }
.method-item.default-item.active { border-color: #f0a51c; box-shadow: 0 0 0 1px rgba(240,165,28,.3); }
.tag-default { background: linear-gradient(135deg, #fbe6b8, #f8d487); color: #97600a; border: 1px solid #f0c46a; border-radius: 20px; padding: 1px 7px; font-size: 10px; font-weight: 700; white-space: nowrap; }
.group-block.is-builtin .group-head { background: linear-gradient(135deg, rgba(245,166,35,.12), rgba(245,166,35,.04)); border-color: #f0d9a8; }
.group-block.is-builtin .gh-badge { color: #d98a0c; }
.group-block.is-builtin .gh-left, .group-block.is-builtin .gh-count { color: #b8730a; }
.group-block.is-builtin .gh-count { background: rgba(240,165,28,.16); }
.move-menu { margin-top: 8px; border: 1px solid var(--line); border-radius: 8px; background: var(--card-bg, #fff); overflow: hidden; }
.mm-title { font-size: 10.5px; color: var(--muted); padding: 6px 9px; background: var(--line-soft); }
.mm-opt { width: 100%; display: flex; align-items: center; justify-content: space-between; border: none; background: transparent; color: var(--text-2); font-size: 12px; padding: 7px 9px; cursor: pointer; text-align: left; box-sizing: border-box; }
.mm-opt:hover { background: var(--primary-soft); color: var(--primary); }
.mm-opt.cur { color: var(--primary); font-weight: 600; }
.method-item { border: 1px solid var(--line); border-radius: 10px; padding: 10px 11px; background: var(--bg); transition: border-color .15s, box-shadow .15s; flex-shrink: 0; }
.method-item.active { border-color: var(--primary); box-shadow: 0 0 0 1px var(--primary-soft); }
.method-item.disabled { opacity: .6; }
.mi-top { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.mi-name { font-size: 13px; font-weight: 600; color: var(--text); cursor: text; }
.mi-name-input { width: 100%; font-size: 13px; font-weight: 600; padding: 4px 7px; border: 1px solid var(--primary); border-radius: 6px; outline: none; background: var(--card-bg, #fff); color: var(--text); box-sizing: border-box; }
.tag-dev { background: var(--primary-soft); color: var(--primary); border-radius: 20px; padding: 1px 7px; font-size: 10px; }
.tag-builtin { background: linear-gradient(135deg, #fbe6b8, #f8d487); color: #97600a; border: 1px solid #f0c46a; border-radius: 20px; padding: 1px 7px; font-size: 10px; font-weight: 700; white-space: nowrap; }
.mi-types { display: flex; flex-wrap: wrap; gap: 4px; margin: 7px 0; }
.type-edit-trigger { display: inline-flex; align-items: center; flex-wrap: wrap; gap: 4px; background: transparent; border: 1px dashed transparent; border-radius: 6px; padding: 2px 4px; cursor: pointer; text-align: left; }
.type-edit-trigger:hover { border-color: var(--line); background: var(--line-soft); }
.te-pencil { color: var(--muted); margin-left: 2px; opacity: .7; }
.type-chip { background: var(--line-soft); color: var(--text-2); border-radius: 5px; padding: 1px 6px; font-size: 10px; font-family: ui-monospace, Menlo, Consolas, monospace; }
.type-none { color: var(--muted); font-size: 11px; }
.mi-type-editor { background: var(--line-soft); border: 1px solid var(--line); border-radius: 8px; padding: 8px; margin: 4px 0 10px; }
.mte-toolbar { display: flex; justify-content: space-between; align-items: center; font-size: 10.5px; color: var(--muted); margin-bottom: 6px; }
.mte-toolbar button { background: transparent; border: none; color: var(--primary); cursor: pointer; font-size: 10.5px; }
.mte-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px; }
.mte-opt { display: flex; align-items: center; gap: 4px; font-size: 10.5px; padding: 4px 5px; border: 1px solid var(--line); border-radius: 6px; background: var(--card-bg, #fff); color: var(--text-2); cursor: pointer; }
.mte-opt.checked { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); }
.mte-opt .cbox { width: 12px; height: 12px; border: 1px solid var(--line); border-radius: 3px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; }
.mte-opt.checked .cbox { background: var(--primary); border-color: var(--primary); color: #fff; }
.mte-foot { display: flex; justify-content: space-between; align-items: center; margin-top: 7px; font-size: 10px; color: var(--muted); }
.mte-done { background: var(--primary); color: #fff; border: none; border-radius: 6px; padding: 3px 10px; font-size: 10.5px; cursor: pointer; }
.mi-actions { display: flex; gap: 5px; flex-wrap: wrap; }
.mi-btn { flex: 1 1 0; min-width: 56px; display: inline-flex; align-items: center; justify-content: center; gap: 3px; border: 1px solid var(--line); background: var(--bg); color: var(--text-2); border-radius: 6px; padding: 5px 3px; font-size: 10.5px; cursor: pointer; white-space: nowrap; }
.mi-btn:hover:not(:disabled) { background: var(--line-soft); }
.mi-btn.primary { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); }
.mi-btn.duplicate { border-color: #c7d2fe; color: #4f46e5; background: #eef2ff; }
.mi-btn.duplicate:hover { background: #e0e7ff; }
.mi-btn.is-default { border-color: #f0c46a; color: #97600a; background: linear-gradient(135deg, #fbe6b8, #f8d487); font-weight: 600; }
.mi-btn.is-default:hover { background: #f6d48a; }
.mi-btn.danger { color: #d14343; }
.mi-btn.danger:hover { background: #fdeaea; }
.mi-btn:disabled { opacity: .45; cursor: default; }
.params { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 13px; padding-top: 13px; border-top: 1px solid var(--line); }
.mp-io { display: inline-flex; gap: 6px; }
.io-btn { display: inline-flex; align-items: center; gap: 4px; padding: 4px 9px; font-size: 12px; border: 1px solid var(--line); background: var(--bg); color: var(--text-2); border-radius: 7px; cursor: pointer; }
.io-btn:hover { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); }
.tag-team { font-size: 10.5px; padding: 1px 7px; border-radius: 999px; background: #eef4ff; color: #2f6fed; border: 1px solid #cfe0ff; max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mi-ro { display: inline-flex; align-items: center; gap: 4px; font-size: 11.5px; color: var(--muted); padding: 3px 6px; }
</style>
