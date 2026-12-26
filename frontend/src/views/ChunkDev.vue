<template>
  <div class="chunkdev-page">
    <div class="page-head">
      <div class="head-left">
        <h1><Code2 :size="22" class="head-ic" /> 解析与切块</h1>
        <p>左侧管理解析 / 切块方法，右侧编写代码并用真实文档或文本即时运行预览。代码在受限沙箱中执行，print 输出与报错都会显示在 Console。</p>
        <p class="scope-note">作用范围：解析 / 切块方法默认按账号隔离（<b>只对当前账号的知识库生效</b>）；也可写成<b>团队共享方法</b>——团队所有者 / 管理员创建后，全团队可见可绑定，仅所有者 / 管理员 / 创建者可改。入库与重建时按「知识库 → 切块设置」里按文件类型绑定的方法执行，提交新代码后可一键重建受影响文档。</p>
      </div>
      <div v-if="authState.user?.is_admin" class="head-actions">
        <router-link to="/security" class="sandbox-link"><ShieldAlert :size="14" /> 沙箱限制设置</router-link>
      </div>
    </div>

    <div class="top-tabs">
      <button :class="{ active: topTab === 'chunk' }" @click="topTab = 'chunk'"><Code2 :size="15" /> 自定义切块</button>
      <button :class="{ active: topTab === 'parse' }" @click="topTab = 'parse'"><FileText :size="15" /> 自定义解析</button>
    </div>

    <div class="scope-row">
      <span class="scope-label"><Layers3 :size="14" /> 方法范围</span>
      <button v-for="s in methodScopes" :key="s.scope === 'team' ? `team:${s.team_id}` : 'personal'"
        class="scope-btn" :class="{ active: (s.scope === 'team' ? `team:${s.team_id}` : 'personal') === scopeKey }"
        @click="switchScope(s.scope === 'team' ? `team:${s.team_id}` : 'personal')">
        {{ s.scope === 'team' ? `团队 · ${s.label}` : s.label }}
        <em v-if="s.scope === 'team' && !s.can_edit" class="scope-ro">只读</em>
      </button>
      <span v-if="scopeReadOnly" class="scope-hint"><LockKeyhole :size="12" /> 团队共享方法仅团队所有者 / 管理员可新建与编辑，你在此范围只读；仍可在知识库「切块设置」里绑定使用。</span>
    </div>

    <div v-show="topTab === 'chunk'" class="workbench">
      <ChunkMethodPanel />
      <ChunkWorkbench />
    </div>

    <div v-show="topTab === 'parse'" class="workbench">
      <ParseMethodPanel />
      <ParseWorkbench />
    </div>

    <!-- 美化后的引用确认弹窗 -->
    <Teleport to="body">
      <transition name="cfm2">
        <div v-if="confirmData" class="cfm2-mask" @click.self="confirmData = null">
          <div class="cfm2-box" role="alertdialog">
            <button class="cfm2-x" @click="confirmData = null" title="关闭"><span class="x-glyph">×</span></button>
            <div class="cfm2-icon" :class="{ safe: !confirmData.refs?.total, warn: !!confirmData.refs?.total }">
              <AlertTriangle v-if="confirmData.refs?.total" :size="24" />
              <ShieldCheck v-else :size="24" />
            </div>
            <h3 class="cfm2-title">{{ confirmTitle }}</h3>
            <p class="cfm2-sub">
              切块方法「<b>{{ confirmData.method.name }}</b>」支持类型
              <span class="cfm2-types"><span v-for="t in confirmData.method.types" :key="t" class="type-chip">{{ t }}</span><span v-if="!confirmData.method.types.length">未设置</span></span>
            </p>

            <div v-if="confirmBusy" class="cfm2-loading"><LoaderCircle :size="15" class="spin" /> 正在检查引用…</div>
            <template v-else-if="confirmData.refs?.total">
              <div class="cfm2-alert">
                <AlertTriangle :size="15" />
                <span>检测到 <b>{{ confirmData.refs.total }}</b> 篇知识库文档使用了此切块方法，{{ confirmData.action === 'delete' ? '删除后这些文档的切块方式记录将失效。' : '禁用后这些文档将无法继续使用该方式重建。' }}</span>
              </div>
              <div class="cfm2-refs">
                <div v-for="kb in confirmData.refs.kbs" :key="kb.name" class="ref-group">
                  <div class="ref-kb"><BookOpen :size="13" /> {{ kb.name }} <span class="ref-num">{{ kb.docs.length }}</span></div>
                  <div class="ref-docs">
                    <span v-for="(doc, i) in kb.docs" :key="i" class="ref-doc"><FileText :size="11" /> {{ doc }}</span>
                  </div>
                </div>
              </div>
            </template>
            <div v-else class="cfm2-safe">
              <CheckCircle2 :size="15" /> 当前没有知识库文档引用此切块方法，可安全操作。
            </div>

            <div class="cfm2-actions">
              <button class="secondary" @click="confirmData = null">取消</button>
              <button class="danger-solid" @click="doConfirm">
                {{ confirmData.action === 'delete' ? '确认删除' : confirmData.action === 'disable' ? '确认禁用' : '确认启用' }}
              </button>
            </div>
          </div>
        </div>
      </transition>
    </Teleport>

    <!-- 删除分组确认弹窗 -->
    <Teleport to="body">
      <transition name="cfm2">
        <div v-if="pendingDeleteGroup" class="cfm2-mask" @click.self="pendingDeleteGroup = null">
          <div class="cfm2-box" role="alertdialog">
            <button class="cfm2-x" @click="pendingDeleteGroup = null" title="关闭"><span class="x-glyph">×</span></button>
            <div class="cfm2-icon warn"><AlertTriangle :size="24" /></div>
            <h3 class="cfm2-title">删除空分组</h3>
            <p class="cfm2-sub">
              确定删除分组「<b>{{ pendingDeleteGroup.group.name }}</b>」吗？该分组当前为空，删除不会影响任何方法。
            </p>
            <div class="cfm2-actions">
              <button class="secondary" @click="pendingDeleteGroup = null">取消</button>
              <button class="danger-solid" @click="doDeleteGroup">确认删除</button>
            </div>
          </div>
        </div>
      </transition>
    </Teleport>

    <!-- 自定义解析：删除方法确认弹窗 -->
    <Teleport to="body">
      <transition name="cfm2">
        <div v-if="pendingDeleteParseMethod" class="cfm2-mask" @click.self="pendingDeleteParseMethod = null">
          <div class="cfm2-box" role="alertdialog">
            <button class="cfm2-x" @click="pendingDeleteParseMethod = null" title="关闭"><span class="x-glyph">×</span></button>
            <div class="cfm2-icon warn"><AlertTriangle :size="24" /></div>
            <h3 class="cfm2-title">删除解析方法</h3>
            <p class="cfm2-sub">
              确定删除解析方法「<b>{{ pendingDeleteParseMethod.name }}</b>」吗？删除后无法恢复。
            </p>
            <div class="cfm2-actions">
              <button class="secondary" @click="pendingDeleteParseMethod = null">取消</button>
              <button class="danger-solid" @click="doDeleteParseMethod">确认删除</button>
            </div>
          </div>
        </div>
      </transition>
    </Teleport>

    <!-- 自定义解析：删除空分组确认弹窗 -->
    <Teleport to="body">
      <transition name="cfm2">
        <div v-if="pendingDeleteParseGroup" class="cfm2-mask" @click.self="pendingDeleteParseGroup = null">
          <div class="cfm2-box" role="alertdialog">
            <button class="cfm2-x" @click="pendingDeleteParseGroup = null" title="关闭"><span class="x-glyph">×</span></button>
            <div class="cfm2-icon warn"><AlertTriangle :size="24" /></div>
            <h3 class="cfm2-title">删除空分组</h3>
            <p class="cfm2-sub">
              确定删除分组「<b>{{ pendingDeleteParseGroup.group.name }}</b>」吗？该分组当前为空，删除不会影响任何方法。
            </p>
            <div class="cfm2-actions">
              <button class="secondary" @click="pendingDeleteParseGroup = null">取消</button>
              <button class="danger-solid" @click="doDeleteParseGroup">确认删除</button>
            </div>
          </div>
        </div>
      </transition>
    </Teleport>

    <!-- 提交 diff 确认弹窗 -->
    <Teleport to="body">
      <transition name="cfm2">
        <div v-if="diffData" class="diff-mask" @click.self="diffData = null">
          <div class="diff-box" role="dialog">
            <button class="cfm2-x" @click="diffData = null" title="关闭"><span class="x-glyph">×</span></button>
            <div class="diff-head">
              <div class="diff-ic"><GitCompare :size="22" /></div>
              <div class="diff-ttl">
                <h3>提交变更确认</h3>
                <p>切块方法「<b>{{ diffData.method.name }}</b>」 · 上一次提交 → 本次提交</p>
              </div>
            </div>
            <div class="diff-stat">
              <span class="ds-add">+ {{ diffData.adds }} 行新增</span>
              <span class="ds-del">− {{ diffData.dels }} 行删除</span>
              <span class="ds-note">确认后本次保存的代码将成为正式切块逻辑</span>
            </div>
            <div class="diff-view">
              <div v-for="(r, i) in diffData.rows" :key="i" class="diff-line" :class="r.type">
                <span class="dl-no">{{ r.on != null ? r.on : '' }}</span>
                <span class="dl-no">{{ r.nn != null ? r.nn : '' }}</span>
                <span class="dl-sg">{{ r.type === 'add' ? '+' : r.type === 'del' ? '−' : ' ' }}</span>
                <pre class="dl-tx">{{ r.text }}</pre>
              </div>
            </div>
            <div class="cfm2-actions">
              <button class="secondary" @click="diffData = null">取消</button>
              <button class="primary" @click="confirmCommit">确认提交</button>
            </div>
          </div>
        </div>
      </transition>
    </Teleport>

    <!-- 提交/保存后：受影响文档提示（可一键重建） -->
    <Teleport to="body">
      <transition name="cfm2">
        <div v-if="rebuildPrompt" class="diff-mask" @click.self="rebuildPrompt = null">
          <div class="diff-box rbd-box" role="dialog">
            <button class="cfm2-x" @click="rebuildPrompt = null" title="关闭"><span class="x-glyph">×</span></button>
            <div class="diff-head">
              <div class="diff-ic"><RotateCcw :size="22" /></div>
              <div class="diff-ttl">
                <h3>{{ rebuildPrompt.total }} 篇文档受本次改动影响</h3>
                <p>{{ rebuildPrompt.kind === 'parse' ? '解析' : '切块' }}方法「<b>{{ rebuildPrompt.name }}</b>」已更新<template v-if="rebuildPrompt.used">，其中 {{ rebuildPrompt.used }} 篇仍是用旧代码生成的索引</template><template v-if="rebuildPrompt.bound">，{{ rebuildPrompt.bound }} 篇按当前绑定会用到该方法</template>。重建会用新代码重新解析 / 切块并重新向量化。</p>
              </div>
            </div>
            <div class="rbd-list">
              <div v-for="d in rebuildPrompt.docs.slice(0, 50)" :key="d.id" class="rbd-row">
                <span class="rbd-kb">{{ d.kb_name }}</span>
                <span class="rbd-file" :title="d.filename">{{ d.filename }}</span>
                <span class="rbd-tag" :class="d.reason">{{ d.reason === 'used' ? '旧代码产物' : '已绑定该方法' }}</span>
              </div>
              <div v-if="rebuildPrompt.total > 50" class="rbd-more">另有 {{ rebuildPrompt.total - 50 }} 篇未列出…</div>
            </div>
            <p class="rbd-hint">重建在后台进行，未完成前文档仍保持原索引；进度可在对应知识库详情页查看。也可以稍后在「知识库详情 → 批量重建」里自行选择文档处理。</p>
            <div class="cfm2-actions">
              <button class="secondary" @click="rebuildPrompt = null" :disabled="rebuildPrompt.loading">稍后处理</button>
              <button class="primary" @click="rebuildAffected" :disabled="rebuildPrompt.loading">{{ rebuildPrompt.loading ? '正在提交…' : `一键重建 ${rebuildPrompt.total} 篇` }}</button>
            </div>
          </div>
        </div>
      </transition>
    </Teleport>

    <!-- 导出 / 导入弹窗：切块方法（弹窗与勾选逻辑在 chunkdev/MethodTransfer.vue，父级只负责把导入结果写回） -->
    <MethodTransfer ref="chunkTransfer" kind="chunk" :methods="exportableMethods" :groups="groups" @import="applyChunkImport" />

    <!-- 导出 / 导入弹窗：解析方法 -->
    <MethodTransfer ref="parseTransfer" kind="parse" :methods="parseExportableMethods" :groups="parseGroups" @import="applyParseImport" />
  </div>
</template>

<script setup>
import { ref, watch, onMounted, onUnmounted, provide } from 'vue'
import {
  Code2, FileText, Layers3, LockKeyhole, ShieldAlert, AlertTriangle, ShieldCheck,
  LoaderCircle, BookOpen, RotateCcw, GitCompare,
} from 'lucide-vue-next'
import { authState } from '../store'
import MethodTransfer from './chunkdev/MethodTransfer.vue'
import ChunkMethodPanel from './chunkdev/ChunkMethodPanel.vue'
import ChunkWorkbench from './chunkdev/ChunkWorkbench.vue'
import ParseMethodPanel from './chunkdev/ParseMethodPanel.vue'
import ParseWorkbench from './chunkdev/ParseWorkbench.vue'
import { CHUNKDEV_KEY } from './chunkdev/context'
import { useChunkShared } from './chunkdev/useChunkShared'
import { useChunkMethods } from './chunkdev/useChunkMethods'
import { useParseMethods } from './chunkdev/useParseMethods'

// 页面级状态：只保留顶部页签与初始化；其余状态下沉到三个 composable，经 provide 共享给子组件
const TOP_TAB_KEY = 'chunkdev_top_tab'
const topTab = ref(localStorage.getItem(TOP_TAB_KEY) === 'parse' ? 'parse' : 'chunk')
watch(topTab, v => localStorage.setItem(TOP_TAB_KEY, v))

const shared = useChunkShared()
const chunk = useChunkMethods(shared)
const parse = useParseMethods(shared)
const ctx = { ...shared, ...chunk, ...parse }
provide(CHUNKDEV_KEY, ctx)

const {
  methodScopes, scopeKey, scopeReadOnly, switchScope,
  confirmData, confirmBusy, confirmTitle, doConfirm, pendingDeleteGroup, doDeleteGroup,
  pendingDeleteParseMethod, doDeleteParseMethod, pendingDeleteParseGroup, doDeleteParseGroup,
  diffData, confirmCommit, rebuildPrompt, rebuildAffected,
  chunkTransfer, exportableMethods, groups, applyChunkImport,
  parseTransfer, parseExportableMethods, parseGroups, applyParseImport,
} = ctx

parse.loadParseMethods()

onMounted(() => {
  window.addEventListener('keydown', chunk.onKeydown)
  chunk.init()
})
onUnmounted(() => { window.removeEventListener('keydown', chunk.onKeydown) })
</script>

<style scoped>
.chunkdev-page { width: 100%; display: flex; flex-direction: column; height: calc(100dvh - 56px); padding: 18px 20px 20px; box-sizing: border-box; }
.top-tabs { display: flex; gap: 6px; margin-bottom: 14px; border-bottom: 1px solid var(--line); flex-shrink: 0; }
.top-tabs button { display: flex; align-items: center; gap: 6px; border: none; background: transparent; padding: 9px 16px; font-size: 14px; cursor: pointer; color: var(--muted); border-bottom: 2px solid transparent; margin-bottom: -1px; white-space: nowrap; }
.top-tabs button:hover { color: var(--text); }
.top-tabs button.active { color: var(--primary); font-weight: 700; border-bottom-color: var(--primary); }
.page-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; margin-bottom: 14px; flex-shrink: 0; }
.page-head h1 { font-size: 23px; display: flex; align-items: center; gap: 9px; }
.page-head p { color: var(--text-2); font-size: 12.5px; margin-top: 5px; max-width: 860px; line-height: 1.5; }
.scope-note { padding: 6px 10px; border-left: 3px solid var(--primary); background: var(--primary-soft); border-radius: 0 7px 7px 0; max-width: 900px; }
.scope-note b { color: var(--primary); }
.sandbox-link { display: inline-flex; align-items: center; gap: 6px; padding: 7px 12px; border: 1px solid var(--line); border-radius: 9px; font-size: 12.5px; color: var(--text-2); background: var(--card-bg, #fff); white-space: nowrap; }
.sandbox-link:hover { border-color: var(--primary); color: var(--primary); }
.workbench { display: grid; grid-template-columns: 300px minmax(0, 1fr); gap: 14px; flex: 1; min-height: 0; }
.method-panel { display: flex; flex-direction: column; min-height: 0; padding: 14px; }
.gi-name-input { font-size: 12.5px; font-weight: 600; padding: 2px 6px; border: 1px solid var(--primary); border-radius: 6px; outline: none; background: var(--card-bg, #fff); color: var(--text); width: 120px; }
.mi-name { font-size: 13px; font-weight: 600; color: var(--text); cursor: text; }
.mi-name-input { width: 100%; font-size: 13px; font-weight: 600; padding: 4px 7px; border: 1px solid var(--primary); border-radius: 6px; outline: none; background: var(--card-bg, #fff); color: var(--text); box-sizing: border-box; }
.type-chip { background: var(--line-soft); color: var(--text-2); border-radius: 5px; padding: 1px 6px; font-size: 10px; font-family: ui-monospace, Menlo, Consolas, monospace; }
.params { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 13px; padding-top: 13px; border-top: 1px solid var(--line); }
.cfm2-mask { position: fixed; inset: 0; z-index: 2000; background: rgba(15,18,32,.5); backdrop-filter: blur(4px); display: flex; align-items: center; justify-content: center; padding: 20px; }
.cfm2-box { position: relative; width: min(480px, 100%); max-height: 86vh; overflow: auto; background: var(--card-bg, #fff); border-radius: 16px; padding: 24px; box-shadow: 0 24px 70px rgba(0,0,0,.28); }
.cfm2-x { position: absolute; top: 14px; right: 14px; border: 1px solid #d5dae5 !important; background: #fff !important; color: #1e2433 !important; width: 30px; height: 30px; border-radius: 8px; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; transition: background .15s, color .15s; padding: 0; }
.cfm2-x .x-glyph { font-size: 22px; line-height: 1; font-weight: 400; color: #1e2433; margin-top: -3px; }
.cfm2-x:hover { background: var(--danger) !important; color: #fff !important; border-color: var(--danger) !important; transform: none; }
.cfm2-x:hover .x-glyph { color: #fff; }
.cfm2-icon { width: 46px; height: 46px; border-radius: 13px; display: inline-flex; align-items: center; justify-content: center; margin-bottom: 14px; }
.cfm2-icon.warn { background: #fff3e0; color: #e0861a; }
.cfm2-icon.safe { background: #e7f8f0; color: #149666; }
.cfm2-title { font-size: 18px; margin-bottom: 6px; }
.cfm2-sub { font-size: 12.5px; color: var(--text-2); line-height: 1.6; margin-bottom: 14px; }
.cfm2-sub code { background: var(--line-soft); border-radius: 5px; padding: 1px 6px; font-family: ui-monospace, Menlo, Consolas, monospace; }
.cfm2-types { display: inline-flex; gap: 4px; flex-wrap: wrap; vertical-align: middle; }
.cfm2-loading { display: flex; align-items: center; gap: 8px; color: var(--muted); font-size: 13px; padding: 18px 0; }
.spin { animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
.cfm2-alert { display: flex; gap: 8px; align-items: flex-start; background: #fff6ec; color: #9a5b12; border: 1px solid #f7dfbf; border-radius: 9px; padding: 10px 12px; font-size: 12.5px; line-height: 1.55; margin-bottom: 12px; }
.cfm2-alert svg { flex-shrink: 0; margin-top: 1px; }
.cfm2-refs { display: flex; flex-direction: column; gap: 10px; max-height: 240px; overflow: auto; }
.ref-group { border: 1px solid var(--line); border-radius: 9px; padding: 10px 12px; }
.ref-kb { display: flex; align-items: center; gap: 6px; font-size: 12.5px; font-weight: 600; color: var(--text); margin-bottom: 7px; }
.ref-num { background: var(--line-soft); color: var(--muted); border-radius: 20px; padding: 0 7px; font-size: 11px; font-weight: 500; }
.ref-docs { display: flex; flex-wrap: wrap; gap: 5px; }
.ref-doc { display: inline-flex; align-items: center; gap: 4px; background: var(--line-soft); color: var(--text-2); border-radius: 6px; padding: 3px 7px; font-size: 11px; }
.cfm2-safe { display: flex; align-items: center; gap: 8px; background: #eefaf4; color: #12845c; border-radius: 9px; padding: 11px 12px; font-size: 12.5px; }
.cfm2-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 20px; }
.cfm2-actions button { min-width: 86px; }
.diff-mask { position: fixed; inset: 0; z-index: 2100; background: rgba(15,18,32,.55); backdrop-filter: blur(4px); display: flex; align-items: center; justify-content: center; padding: 20px; }
.diff-box { position: relative; width: min(860px, 100%); max-height: 88vh; overflow: auto; background: var(--card-bg, #fff); border-radius: 16px; padding: 24px; box-shadow: 0 24px 70px rgba(0,0,0,.3); display: flex; flex-direction: column; }
.diff-head { display: flex; align-items: center; gap: 13px; margin-bottom: 14px; padding-right: 30px; }
.diff-ic { width: 44px; height: 44px; border-radius: 12px; display: inline-flex; align-items: center; justify-content: center; background: var(--primary-soft); color: var(--primary); flex-shrink: 0; }
.diff-ttl h3 { font-size: 18px; margin-bottom: 4px; }
.diff-ttl p { font-size: 12.5px; color: var(--text-2); }
.diff-ttl p b { color: var(--primary); }
.diff-stat { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 10px; font-size: 12px; }
.ds-add { color: #12845c; background: #e7f8f0; border-radius: 6px; padding: 3px 9px; font-weight: 600; }
.ds-del { color: #d14343; background: #fdeaea; border-radius: 6px; padding: 3px 9px; font-weight: 600; }
.ds-note { color: var(--muted); }
.diff-view { flex: 1; min-height: 160px; max-height: 50vh; overflow: auto; background: #1a1f2e; border-radius: 10px; padding: 8px 0; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11.5px; line-height: 1.7; }
.diff-view::-webkit-scrollbar { width: 9px; height: 9px; }
.diff-view::-webkit-scrollbar-thumb { background: #3b4358; border-radius: 9px; }
.diff-line { display: flex; align-items: flex-start; white-space: pre; min-height: 19px; }
.diff-line .dl-no { width: 38px; flex: 0 0 38px; text-align: right; padding: 0 7px; color: #64748b; user-select: none; border-right: 1px solid rgba(255,255,255,.08); flex-shrink: 0; }
.diff-line .dl-sg { width: 18px; flex: 0 0 18px; text-align: center; color: #64748b; user-select: none; flex-shrink: 0; }
.diff-line .dl-tx { margin: 0; white-space: pre-wrap; word-break: break-all; color: #cbd5e1; flex: 1; padding: 0 8px 0 2px; font: inherit; }
.diff-line.add { background: rgba(52,211,153,.13); }
.diff-line.add .dl-sg, .diff-line.add .dl-tx, .diff-line.add .dl-no { color: #6ee7b7; }
.diff-line.del { background: rgba(248,113,113,.13); }
.diff-line.del .dl-sg, .diff-line.del .dl-tx, .diff-line.del .dl-no { color: #fca5a5; }
.scope-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; font-size: 12.5px; }
.scope-label { display: inline-flex; align-items: center; gap: 5px; color: var(--text-2); font-weight: 600; }
.scope-btn { display: inline-flex; align-items: center; gap: 5px; padding: 5px 11px; border: 1px solid var(--line); border-radius: 999px; background: var(--card-bg, #fff); color: var(--text-2); cursor: pointer; font-size: 12.5px; }
.scope-btn:hover { border-color: var(--primary); color: var(--primary); }
.scope-btn.active { border-color: var(--primary); background: var(--primary-soft); color: var(--primary); font-weight: 600; }
.scope-ro { font-style: normal; font-size: 10.5px; padding: 0 5px; border-radius: 999px; background: #f0f1f5; color: #6b7385; }
.scope-hint { display: inline-flex; align-items: center; gap: 5px; margin-left: 4px; font-size: 12px; color: #8a6d1f; background: #fff8e6; border: 1px solid #f3e2b3; border-radius: 8px; padding: 4px 9px; }
.rbd-box { width: min(680px, 100%); }
.rbd-list { margin-top: 4px; max-height: 280px; overflow: auto; border: 1px solid var(--line); border-radius: 10px; background: var(--bg); }
.rbd-row { display: flex; align-items: center; gap: 10px; padding: 8px 12px; font-size: 12.5px; border-bottom: 1px solid var(--line); }
.rbd-row:last-child { border-bottom: 0; }
.rbd-kb { flex: none; max-width: 140px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; padding: 1px 7px; border-radius: 999px; background: var(--primary-soft); color: var(--primary); font-size: 11px; }
.rbd-file { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text); }
.rbd-tag { flex: none; font-size: 11px; padding: 1px 7px; border-radius: 999px; }
.rbd-tag.used { background: #fdeeee; color: #c0392b; }
.rbd-tag.bound { background: #eef4ff; color: #2f6fed; }
.rbd-more { padding: 8px 12px; font-size: 12px; color: var(--muted); }
.rbd-hint { margin: 10px 0 0; font-size: 12px; color: var(--muted); line-height: 1.6; }
@media (max-width: 1180px) {
  .chunkdev-page {height: auto; min-height: calc(100dvh - 56px);}
  .workbench {grid-template-columns: 1fr;}
}
@media (max-width: 640px) {
  .page-head {flex-direction: column;}
  .head-actions {width: 100%;}
  .head-actions button {flex: 1; justify-content: center;}
}
</style>
