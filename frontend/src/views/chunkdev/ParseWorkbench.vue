<template>
      <div class="dev-area">
        <div class="card code-card">
          <div class="section-title code-head">
            <h3><FileCode2 :size="16" class="sec-ic" /> 解析逻辑 · Python
              <span v-if="parseActiveMethod" class="cur-tag">{{ parseActiveMethod.name }}</span>
            </h3>
            <div class="code-actions">
              <template v-if="parseActiveMethod && !parseActiveMethod.builtin && !parseCodeReadOnly">
                <button class="ghost small save-btn" @click="saveParseCode"><Save :size="14" /> 保存</button>
              </template>
              <span v-else-if="parseActiveMethod" class="builtin-lock"><LockKeyhole :size="13" /> {{ parseActiveMethod.builtin ? '系统内置 · 只读' : '团队共享 · 只读' }}</span>
              <button class="primary small run-btn" @click="runParse" :disabled="parseRunning || !parseFileB64">
                <Play :size="14" /> {{ parseRunning ? '运行中…' : '运行' }}
              </button>
            </div>
          </div>
          <div class="editor-wrap"><CodeEditor v-model="parseCode" :readonly="!!parseActiveMethod?.builtin || parseCodeReadOnly" /></div>
          <div class="code-foot">
            <span class="tip"><Lightbulb :size="13" /> 定义 parse(data, filename)：data 为文件原始字节 bytes，返回全文字符串，或 (全文, page_spans) 保留页码。</span>
            <span class="line-info">{{ parseCodeLineCount }} 行</span>
          </div>
        </div>

        <div class="card console-card">
          <div class="section-title">
            <h3><Terminal :size="16" class="sec-ic" /> Console</h3>
            <button v-if="parseConsole" class="ghost small" @click="copyText(parseConsole, 'Console 输出')"><Copy :size="13" /> 复制</button>
          </div>
          <div class="console-box" :class="{ hasError: !!parseResult?.error }">
            <template v-if="parseConsole">
              <div v-for="(ln, i) in parseConsoleLines" :key="i" class="console-line" :class="lineClass(ln)">{{ ln }}</div>
            </template>
            <div v-else class="console-empty">运行后，print 输出与错误信息显示在这里。</div>
          </div>
        </div>

        <div class="card input-card">
          <div class="section-title st-sticky"><h3><Database :size="16" class="sec-ic" /> 测试文件</h3></div>
          <div class="src-tabs">
            <button :class="{ on: parseSource === 'upload' }" @click="parseSource = 'upload'">上传文件</button>
            <button :class="{ on: parseSource === 'doc' }" @click="switchParseToDoc">已有文档</button>
          </div>
          <div v-if="parseSource === 'doc'" class="src-body">
            <div class="field"><label>知识库</label>
              <select v-model="parseSelKb" @change="onParseKbChange">
                <option value="">请选择知识库</option>
                <option v-for="kb in kbs" :key="kb.id" :value="kb.id">{{ kb.name }}</option>
              </select>
            </div>
            <div class="field"><label>文档</label>
              <select v-model="parseSelDoc" @change="onParseDocChange" :disabled="!parseSelKb">
                <option value="">请选择文档</option>
                <option v-for="d in parseDocs" :key="d.id" :value="d.id">{{ d.filename }}</option>
              </select>
            </div>
            <div v-if="parseDocLoading" class="src-meta">正在读取原文件…</div>
            <div v-else class="src-meta">{{ parseFileName ? `已选：${parseFileName}（${parseFileSize} 字节）` : '选择文档后下载原文件，以原始字节传入解析沙箱。' }}</div>
          </div>
          <div v-else class="src-body">
            <label class="upload-zone" :class="{ drag: parseDragOver }"
              @dragover.prevent="parseDragOver = true" @dragleave.prevent="parseDragOver = false" @drop.prevent="onParseDrop">
              <UploadCloud :size="24" />
              <span v-if="parseFileName">{{ parseFileName }}（{{ parseFileSize }} 字节）</span>
              <span v-else>点击选择或拖拽任意文件到此（按原始字节解析）</span>
              <input type="file" ref="parseFileInput" @change="onParseFile" hidden />
            </label>
            <div class="src-meta">文件以原始字节传入沙箱，代码里用 data.decode(...) 自行解码。</div>
          </div>
        </div>

        <div class="card chunks-card parse-result-card">
          <div class="section-title parse-head">
            <h3><FileText :size="16" class="sec-ic" /> 解析结果 <span v-if="parseResult" class="count-badge">{{ parseResultText.length }} 字符 · {{ parseResultLines.length }} 行</span></h3>
            <button v-if="parseResultText" class="ghost small" @click="copyText(parseResultText, '解析结果')"><Copy :size="13" /> 复制全部</button>
          </div>
          <div class="chunks-body">
            <div v-if="parseRunning" class="chunks-empty">运行中…</div>
            <div v-else-if="!parseResult" class="chunks-empty">上传测试文件并点击「运行」查看解析结果。</div>
            <div v-else-if="!parseResultText" class="chunks-empty">未产生文本。检查代码逻辑或文件内容。</div>
            <div v-else class="parse-result-pre">{{ parsePagedText }}</div>
          </div>
          <div v-if="parseResultLines.length" class="pager">
            <button class="pg-btn" :disabled="parsePage <= 1" @click="parsePage--"><ChevronLeft :size="14" /> 上一页</button>
            <span class="pg-info">{{ parsePage }} / {{ parseTotalPages }}</span>
            <button class="pg-btn" :disabled="parsePage >= parseTotalPages" @click="parsePage++">下一页 <ChevronRight :size="14" /></button>
            <span class="pg-range">{{ parsePageFrom }}–{{ parsePageTo }} 行 / 共 {{ parseResultLines.length }} 行</span>
            <select v-model.number="parsePageSize" class="pg-size" title="每页显示行数">
              <option :value="20">20 行/页</option>
              <option :value="50">50 行/页</option>
              <option :value="100">100 行/页</option>
              <option :value="200">200 行/页</option>
            </select>
          </div>
        </div>
      </div>
</template>

<script setup>
import { inject } from 'vue'
import { FileCode2, Play, Database, UploadCloud, Terminal, Copy, Lightbulb, ChevronLeft, ChevronRight, FileText, Save, LockKeyhole } from 'lucide-vue-next'
import CodeEditor from '../../components/CodeEditor.vue'
import { CHUNKDEV_KEY } from './context'

const d = inject(CHUNKDEV_KEY)
const { chunks, code, copyText, kbs, lineClass, onParseDocChange,
  onParseDrop, onParseFile, onParseKbChange, parseActiveMethod, parseCode, parseCodeLineCount,
  parseCodeReadOnly, parseConsole, parseConsoleLines, parseDocLoading, parseDocs, parseDragOver,
  parseFileB64, parseFileInput, parseFileName, parseFileSize, parsePage, parsePageFrom,
  parsePageSize, parsePageTo, parsePagedText, parseResult, parseResultLines, parseResultText,
  parseRunning, parseSelDoc, parseSelKb, parseSource, parseTotalPages, result,
  run, runParse, saveParseCode, switchParseToDoc } = d
</script>

<style scoped>
.parse-result-pre { flex: 1; min-height: 0; overflow: auto; margin: 0; padding: 12px; background: var(--code-bg, #f7f8fa); border-radius: 8px; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px; line-height: 1.6; white-space: pre-wrap; word-break: break-word; }
.run-btn { display: inline-flex; align-items: center; gap: 6px; }
.section-title h3 { font-size: 14px; display: flex; align-items: center; gap: 7px; }
.code-head { align-items: center; }
.code-actions { display: flex; gap: 8px; margin-left: auto; }
.code-actions button.small, button.ghost.small { padding: 5px 10px; font-size: 12px; display: inline-flex; align-items: center; gap: 5px; }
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
.pager { display: flex; align-items: center; gap: 7px; margin-top: 9px; flex-shrink: 0; }
.pg-btn { height: 27px; padding: 0 9px; display: inline-flex; align-items: center; gap: 3px; border: 1px solid var(--line); border-radius: 6px; background: var(--bg); color: var(--text-2); font-size: 11.5px; cursor: pointer; white-space: nowrap; }
.pg-btn:hover:not(:disabled) { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); }
.pg-btn:disabled { opacity: .4; cursor: default; }
.pg-info { font-size: 11.5px; color: var(--text-2); background: var(--line-soft); border-radius: 6px; padding: 4px 9px; white-space: nowrap; font-variant-numeric: tabular-nums; }
.pg-size { margin-left: auto; width: 88px; min-width: 88px; flex: 0 0 88px; font-size: 11.5px; padding: 4px 22px 4px 8px !important; border: 1px solid var(--line); border-radius: 6px; background: var(--bg); color: var(--text-2); cursor: pointer; box-sizing: border-box; }
.pg-range { font-size: 11px; color: var(--muted); white-space: nowrap; font-variant-numeric: tabular-nums; }
.parse-result-card { align-self: stretch; }
.parse-result-card .parse-head { flex-wrap: wrap; row-gap: 8px; }
.parse-result-card .chunks-body { flex: 1; min-height: 0; }
.parse-result-card .parse-result-pre { flex: 1; min-height: 0; }
@media (max-width: 1400px) {
  .parse-result-card .pg-range {display: none;}
}
.st-sticky { position: sticky; top: -14px; z-index: 2; background: var(--card-bg, #fff); padding-bottom: 6px; }
.src-tabs { display: flex; gap: 5px; margin: 10px 0 11px; border-bottom: 1px solid var(--line); flex-shrink: 0; }
.src-tabs button { border: none; background: transparent; padding: 7px 12px; font-size: 12.5px; color: var(--muted); cursor: pointer; border-bottom: 2px solid transparent; margin-bottom: -1px; }
.src-tabs button:hover { color: var(--text); }
.src-tabs button.on { color: var(--primary); border-bottom-color: var(--primary); font-weight: 600; }
.src-body { display: flex; flex-direction: column; gap: 9px; }
.src-meta { color: var(--muted); font-size: 11px; }
.upload-zone { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; min-height: 130px; border: 2px dashed var(--line); border-radius: 11px; color: var(--muted); font-size: 12.5px; cursor: pointer; text-align: center; padding: 14px; transition: all .15s; }
.upload-zone:hover, .upload-zone.drag { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); }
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
