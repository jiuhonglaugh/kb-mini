<template>
      <div class="dev-area">
        <!-- ① 切块逻辑：左上，3/5 宽，1/2 高 -->
        <div class="card code-card">
          <div class="section-title code-head">
            <h3><FileCode2 :size="16" class="sec-ic" /> 切块逻辑 · Python
              <span v-if="currentMethod" class="cur-tag">{{ currentMethod.name }}</span>
            </h3>
            <div class="code-actions">
              <template v-if="!currentMethod?.is_builtin && !codeReadOnly">
                <button class="ghost small" @click="resetCode" :disabled="!currentMethod" title="恢复到已提交的代码"><RotateCcw :size="14" /> 重置</button>
                <button class="ghost small commit-btn" :class="{ ready: canCommit }" @click="openCommit" :disabled="!currentMethod" title="提交前需测试过已保存的代码（粘贴/上传/文档均可）"><GitCompare :size="14" /> 提交</button>
                <button class="ghost small save-btn" @click="saveCode" :disabled="!currentMethod" title="保存当前代码用于测试（Ctrl+S）"><Save :size="14" /> 保存</button>
              </template>
              <span v-else class="builtin-lock"><LockKeyhole :size="13" /> {{ currentMethod?.is_builtin ? '系统内置 · 只读' : '团队共享 · 只读' }}</span>
              <button class="primary small run-btn" @click="run" :disabled="running || !inputText.trim()">
                <Play :size="14" /> {{ running ? '运行中…' : '运行' }}
              </button>
            </div>
          </div>
          <div class="editor-wrap"><CodeEditor v-model="code" :readonly="!!currentMethod?.is_builtin || codeReadOnly" /></div>
          <div class="code-foot">
            <span v-if="currentMethod?.is_builtin" class="tip"><LockKeyhole :size="13" /> 内置方法由系统提供，所有用户可见、不可编辑；可运行测试查看效果。</span>
            <span v-else class="tip"><Lightbulb :size="13" /> 支持 re / math / json · 修改后需点「保存」或 Ctrl+S · 状态：<b class="cstatus" :class="codeStatus.cls">{{ codeStatus.text }}</b></span>
            <span class="line-info">{{ codeLineCount }} 行</span>
          </div>
        </div>

        <!-- ② Console：右上，2/5 宽，与切块逻辑同高 -->
        <div class="card console-card">
          <div class="section-title">
            <h3><Terminal :size="16" class="sec-ic" /> Console</h3>
            <button v-if="consoleText" class="ghost small" @click="copyText(consoleText, 'Console 输出')"><Copy :size="13" /> 复制</button>
          </div>
          <div class="console-box" :class="{ hasError: !!lastError }">
            <template v-if="consoleText">
              <div v-for="(ln, i) in consoleLines" :key="i" class="console-line" :class="lineClass(ln)">{{ ln }}</div>
            </template>
            <div v-else class="console-empty">运行后，print 输出与错误信息显示在这里。</div>
          </div>
        </div>

        <!-- ③ 切块结果：左下，3/5 宽，1/2 高，分页 -->
        <div class="card chunks-card">
          <div class="section-title">
            <h3><Layers3 :size="16" class="sec-ic" /> 切块结果 <span v-if="result" class="count-badge">{{ chunks.length }}</span></h3>
            <button v-if="chunks.length" class="ghost small" @click="copyAllChunks"><Copy :size="13" /> 复制全部</button>
          </div>
          <div class="chunks-body">
            <div v-if="running" class="chunks-empty">运行中…</div>
            <div v-else-if="!result" class="chunks-empty">点击「运行」查看切块结果。</div>
            <div v-else-if="!chunks.length" class="chunks-empty">未产生切块。检查代码逻辑或输入文本。</div>
            <div v-else class="chunk-cols">
              <div v-for="(col, ci) in chunkCols" :key="ci" class="chunk-col">
                <div v-for="item in col" :key="item.index" class="chunk-item">
                  <div class="chunk-head">
                    <span class="chunk-index">#{{ item.index + 1 }}</span>
                    <span class="chunk-len">{{ item.text.length }} 字符</span>
                    <button class="chunk-copy" @click="copyText(item.text, `第 ${item.index + 1} 块`)" title="复制该块"><Copy :size="12" /></button>
                  </div>
                  <div class="chunk-content" :class="{ spread: item.lines.length <= 16 }">
                    <div v-for="(ln, li) in item.lines" :key="li" class="chunk-line">{{ ln === '' ? '\u00a0' : ln }}</div>
                  </div>
                </div>
              </div>
            </div>
          </div>
          <div v-if="chunks.length" class="pager">
            <button class="pg-btn" :disabled="page <= 1" @click="page--"><ChevronLeft :size="14" /> 上一页</button>
            <span class="pg-info">{{ page }} / {{ totalPages }}</span>
            <button class="pg-btn" :disabled="page >= totalPages" @click="page++">下一页 <ChevronRight :size="14" /></button>
            <select v-model.number="pageSize" class="pg-size" title="每页显示条数">
              <option :value="2">2 条/页</option>
              <option :value="5">5 条/页</option>
              <option :value="10">10 条/页</option>
              <option :value="20">20 条/页</option>
            </select>
          </div>
        </div>

        <!-- ④ 测试数据：右下，2/5 宽 -->
        <div class="card input-card">
          <div class="section-title st-sticky"><h3><Database :size="16" class="sec-ic" /> 测试数据</h3></div>
          <div class="src-tabs">
            <button :class="{ on: source === 'paste' }" @click="source = 'paste'">粘贴文本</button>
            <button :class="{ on: source === 'doc' }" @click="switchToDoc">已有文档</button>
            <button :class="{ on: source === 'upload' }" @click="source = 'upload'">上传文件</button>
          </div>

          <div v-if="source === 'paste'" class="src-body">
            <textarea v-model="pasteText" class="text-input" placeholder="在此粘贴要切块的文本…" spellcheck="false"></textarea>
            <div class="src-meta">已输入 {{ pasteText.length }} 字符</div>
          </div>

          <div v-else-if="source === 'doc'" class="src-body">
            <div class="field"><label>知识库</label>
              <select v-model="selKb" @change="onKbChange">
                <option value="">请选择知识库</option>
                <option v-for="kb in kbs" :key="kb.id" :value="kb.id">{{ kb.name }}</option>
              </select>
            </div>
            <div class="field"><label>文档</label>
              <select v-model="selDoc" @change="onDocChange" :disabled="!selKb">
                <option value="">请选择文档</option>
                <option v-for="d in docs" :key="d.id" :value="d.id">{{ d.filename }}</option>
              </select>
            </div>
            <div v-if="docLoading" class="src-meta">加载中…</div>
            <div v-else class="text-preview" :title="inputText">{{ inputText.slice(0, 400) || '选择文档后在此预览文本内容' }}<span v-if="inputText.length > 400">…</span></div>
            <div class="src-meta">文档文本 {{ inputText.length }} 字符（接口最多返回 20000）</div>
          </div>

          <div v-else class="src-body">
            <label class="upload-zone" :class="{ drag: dragOver }"
              @dragover.prevent="dragOver = true" @dragleave.prevent="dragOver = false" @drop.prevent="onDrop">
              <UploadCloud :size="24" />
              <span v-if="uploadName">{{ uploadName }}</span>
              <span v-else>点击选择或拖拽文本文件到此（.txt / .md / .json / .csv 等）</span>
              <input type="file" ref="fileInput" @change="onFile" accept=".txt,.md,.markdown,.json,.jsonl,.csv,.log,.text" hidden />
            </label>
            <div v-if="uploadError" class="warn-mini">{{ uploadError }}</div>
            <div class="text-preview" :title="inputText">{{ inputText.slice(0, 400) || '上传文本文件后在此预览' }}<span v-if="inputText.length > 400">…</span></div>
            <div class="src-meta">文件文本 {{ inputText.length }} 字符</div>
          </div>

          <div class="params">
            <div class="field"><label>切块大小</label><input v-model.number="chunkSize" type="number" min="1" /></div>
            <div class="field"><label>重叠字符</label><input v-model.number="chunkOverlap" type="number" min="0" /></div>
          </div>
        </div>
      </div>
</template>

<script setup>
import { inject } from 'vue'
import { FileCode2, RotateCcw, Play, Database, UploadCloud, Terminal, Layers3, Copy, Lightbulb, ChevronLeft, ChevronRight, Save, GitCompare, LockKeyhole } from 'lucide-vue-next'
import CodeEditor from '../../components/CodeEditor.vue'
import { CHUNKDEV_KEY } from './context'

const d = inject(CHUNKDEV_KEY)
const { canCommit, chunkCols, chunkOverlap, chunkSize, chunks, code,
  codeLineCount, codeReadOnly, codeStatus, consoleLines, consoleText, copyAllChunks,
  copyText, currentMethod, docLoading, docs, dragOver, fileInput,
  inputText, kbs, lastError, lineClass, onDocChange, onDrop,
  onFile, onKbChange, openCommit, page, pageSize, pasteText,
  resetCode, result, run, running, saveCode, selDoc,
  selKb, source, switchToDoc, totalPages, uploadError, uploadName } = d
</script>

<style scoped>
.run-btn { display: inline-flex; align-items: center; gap: 6px; }
.section-title h3 { font-size: 14px; display: flex; align-items: center; gap: 7px; }
.code-head { align-items: center; }
.code-actions { display: flex; gap: 8px; margin-left: auto; }
.code-actions button.small, button.ghost.small { padding: 5px 10px; font-size: 12px; display: inline-flex; align-items: center; gap: 5px; }
.code-actions .commit-btn { border-color: rgba(18,132,92,.45); color: #12845c; }
.code-actions .commit-btn.ready { background: #e7f8f0; box-shadow: 0 0 0 2px rgba(18,132,92,.15); }
.code-actions .commit-btn:hover:not(:disabled) { background: #e7f8f0; border-color: #12845c; color: #0e704d; }
.code-actions .save-btn { border-color: rgba(99,102,241,.4); color: var(--primary); }
.code-actions .save-btn:hover:not(:disabled) { background: var(--primary-soft); }
.builtin-lock { display: inline-flex; align-items: center; gap: 5px; font-size: 11.5px; color: #4f46e5; background: #eef2ff; border: 1px solid #dbe2ff; border-radius: 7px; padding: 5px 10px; }
.method-panel { display: flex; flex-direction: column; min-height: 0; padding: 14px; }
.gi-name-input { font-size: 12.5px; font-weight: 600; padding: 2px 6px; border: 1px solid var(--primary); border-radius: 6px; outline: none; background: var(--card-bg, #fff); color: var(--text); width: 120px; }
.mi-name { font-size: 13px; font-weight: 600; color: var(--text); cursor: text; }
.mi-name-input { width: 100%; font-size: 13px; font-weight: 600; padding: 4px 7px; border: 1px solid var(--primary); border-radius: 6px; outline: none; background: var(--card-bg, #fff); color: var(--text); box-sizing: border-box; }
.dev-area { display: grid; grid-template-columns: 3fr 2fr; grid-template-rows: minmax(0, 1.3fr) minmax(0, 0.9fr); gap: 14px; min-width: 0; min-height: 0; }
.dev-area > .card { display: flex; flex-direction: column; min-height: 0; min-width: 0; overflow: hidden; padding: 14px; }
.code-card { grid-column: 1; grid-row: 1; }
.console-card { grid-column: 2; grid-row: 1; }
.chunks-card { grid-column: 1; grid-row: 2; }
.input-card { grid-column: 2; grid-row: 2; overflow-y: auto !important; }
.cur-tag { background: var(--primary-soft); color: var(--primary); border-radius: 20px; padding: 1px 8px; font-size: 11px; font-weight: 500; }
.editor-wrap { flex: 1; min-height: 0; border: 1px solid var(--line); border-radius: 10px; overflow: hidden; background: #fbfcfe; margin-top: 10px; }
.code-foot { display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-top: 8px; color: var(--muted); font-size: 11px; flex-shrink: 0; }
.code-foot .line-info { flex-shrink: 0; white-space: nowrap; }
.code-foot .tip { display: inline-flex; align-items: center; gap: 5px; flex: 1; min-width: 0; }
.code-foot .cstatus { font-weight: 600; }
.code-foot .cstatus.st-dirty { color: #d08a1e; }
.code-foot .cstatus.st-saved { color: var(--primary); }
.code-foot .cstatus.st-ready { color: #12845c; }
.code-foot .cstatus.ok { color: var(--muted); }
.console-box { flex: 1; min-height: 0; background: #1a1f2e; border-radius: 10px; padding: 12px 14px; margin-top: 10px; overflow: auto; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px; line-height: 1.65; }
.console-box.hasError { box-shadow: inset 0 0 0 1px rgba(239,68,68,.5); }
.console-line { white-space: pre-wrap; word-break: break-all; color: #cbd5e1; }
.console-line.err { color: #f87171; }
.console-line.warn { color: #fbbf24; }
.console-line.done { color: #34d399; }
.console-empty { color: #64748b; }
.chunks-body { flex: 1; min-height: 0; overflow: hidden; display: flex; flex-direction: column; margin-top: 10px; }
.count-badge { background: var(--primary-soft); color: var(--primary); border-radius: 20px; padding: 1px 9px; font-size: 12px; margin-left: 3px; }
.chunks-empty { color: var(--muted); font-size: 13px; padding: 40px 0; text-align: center; }
.chunk-cols { flex: 1; min-height: 0; overflow: auto; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); grid-auto-rows: minmax(0, 1fr); gap: 9px; padding-right: 3px; }
.chunk-col { display: flex; flex-direction: column; gap: 9px; min-width: 0; min-height: 0; }
.chunk-item { border: 1px solid var(--line); border-radius: 9px; overflow: hidden; flex: 1 1 0; min-height: 0; display: flex; flex-direction: column; }
.chunk-head { display: flex; align-items: center; gap: 9px; padding: 6px 11px; background: var(--line-soft); font-size: 11px; color: var(--muted); flex-shrink: 0; }
.chunk-index { color: var(--primary); font-weight: 700; }
.chunk-len { margin-left: auto; }
.chunk-copy { border: none; background: transparent; color: var(--primary); cursor: pointer; display: inline-flex; padding: 2px; }
.chunk-content { margin: 0; padding: 9px 12px; font-size: 12px; line-height: 1.55; flex: 1; min-height: 0; overflow: auto; color: var(--text); }
.chunk-content.spread { display: flex; flex-direction: column; justify-content: space-between; }
.chunk-line { white-space: pre-wrap; word-break: break-word; }
.pager { display: flex; align-items: center; gap: 7px; margin-top: 9px; flex-shrink: 0; }
.pg-btn { height: 27px; padding: 0 9px; display: inline-flex; align-items: center; gap: 3px; border: 1px solid var(--line); border-radius: 6px; background: var(--bg); color: var(--text-2); font-size: 11.5px; cursor: pointer; white-space: nowrap; }
.pg-btn:hover:not(:disabled) { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); }
.pg-btn:disabled { opacity: .4; cursor: default; }
.pg-info { font-size: 11.5px; color: var(--text-2); background: var(--line-soft); border-radius: 6px; padding: 4px 9px; white-space: nowrap; font-variant-numeric: tabular-nums; }
.pg-size { margin-left: auto; width: 88px; min-width: 88px; flex: 0 0 88px; font-size: 11.5px; padding: 4px 22px 4px 8px !important; border: 1px solid var(--line); border-radius: 6px; background: var(--bg); color: var(--text-2); cursor: pointer; box-sizing: border-box; }
.st-sticky { position: sticky; top: -14px; z-index: 2; background: var(--card-bg, #fff); padding-bottom: 6px; }
.src-tabs { display: flex; gap: 5px; margin: 10px 0 11px; border-bottom: 1px solid var(--line); flex-shrink: 0; }
.src-tabs button { border: none; background: transparent; padding: 7px 12px; font-size: 12.5px; color: var(--muted); cursor: pointer; border-bottom: 2px solid transparent; margin-bottom: -1px; }
.src-tabs button:hover { color: var(--text); }
.src-tabs button.on { color: var(--primary); border-bottom-color: var(--primary); font-weight: 600; }
.src-body { display: flex; flex-direction: column; gap: 9px; }
.text-input { min-height: 130px; width: 100%; resize: vertical; border: 1px solid var(--line); border-radius: 9px; padding: 10px 11px; font-size: 13px; font-family: ui-monospace, Menlo, Consolas, monospace; line-height: 1.6; outline: none; box-sizing: border-box; }
.text-input:focus { border-color: var(--primary); }
.src-meta { color: var(--muted); font-size: 11px; }
.text-preview { min-height: 56px; max-height: 88px; overflow: auto; background: var(--line-soft); border-radius: 8px; padding: 8px 10px; font-size: 12px; color: var(--text-2); line-height: 1.5; white-space: pre-wrap; word-break: break-all; }
.upload-zone { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; min-height: 130px; border: 2px dashed var(--line); border-radius: 11px; color: var(--muted); font-size: 12.5px; cursor: pointer; text-align: center; padding: 14px; transition: all .15s; }
.upload-zone:hover, .upload-zone.drag { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); }
.warn-mini { color: #d08a1e; font-size: 12px; }
.params { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 13px; padding-top: 13px; border-top: 1px solid var(--line); }
.field label { display: block; font-size: 12px; color: var(--text-2); margin-bottom: 5px; }
.field input, .field select { width: 100%; box-sizing: border-box; }
@media (max-width: 1180px) {
  .dev-area {grid-template-columns: 1fr; grid-template-rows: none;}
  .dev-area > .card {min-height: 340px;}
  .code-card, .console-card, .chunks-card, .input-card {grid-column: auto; grid-row: auto;}
  .editor-wrap {height: 320px; flex: none;}
  .console-box {min-height: 240px;}
}
</style>
