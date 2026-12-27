<template>
    <transition name="modal">
      <div v-if="zipModal" class="modal-mask" @click.self="closeZipModal">
        <div class="modal zip-modal">
          <div class="zip-head">
            <div class="zip-head-icon">📦</div>
            <div class="zip-head-text">
              <h3>ZIP 批量导入</h3>
              <p>把导出的压缩包整包拖进来，一次入库并建索引，无需手动解压</p>
            </div>
            <button class="ghost zip-close" @click="closeZipModal" aria-label="关闭">✕</button>
          </div>

          <div
            class="zip-drop"
            :class="{ dragging: zipDragging, has: !!zipFile }"
            @click="pickZip"
            @dragover.prevent="zipDragging = true"
            @dragenter.prevent="zipDragging = true"
            @dragleave.prevent="zipDragLeave"
            @drop.prevent="onZipDrop"
          >
            <input ref="zipInput" type="file" accept=".zip,application/zip,application/x-zip-compressed" hidden @click.stop @change="onZipChange" />
            <template v-if="!zipFile">
              <div class="zip-drop-icon">⬆</div>
              <div class="zip-drop-main">将 ZIP 文件拖到此处，或 <b>点击选择文件</b></div>
              <div class="zip-drop-sub">仅支持 .zip 压缩包（最大 100MB，最多 500 个文件）</div>
            </template>
            <div v-else class="zip-file">
              <div class="zip-file-icon">🗜</div>
              <div class="zip-file-meta">
                <b :title="zipFile.name">{{ zipFile.name }}</b>
                <span>{{ fmtSize(zipFile.size) }} · 点击可更换文件</span>
              </div>
              <button class="ghost zip-file-clear" @click.stop="clearZipFile">移除</button>
            </div>
          </div>

          <p class="zip-support">
            支持 PDF / DOCX / Markdown / TXT / CSV / JSON / HTML 等常见格式；自动忽略 <code>__MACOSX</code>、系统隐藏文件与不支持的类型，并按文件名与内容哈希去重。
          </p>

          <div class="zip-opts">
            <div class="zip-opt" :class="{ on: zipOverwrite }">
              <label class="zip-opt-head">
                <input type="checkbox" v-model="zipOverwrite" />
                <span class="zip-opt-title">覆盖更新知识库里的同名文档</span>
              </label>
              <div class="zip-opt-desc">
                <b>勾选</b>：压缩包内与已有文档同名的文件会替换原文档内容并重新切块向量化，文档 ID、历史问答来源与评测引用保持不变。<br />
                <b>不勾选</b>：同名文件不会重复入库，会在结果里列明失败原因（知识库内已存在同名文档）。
              </div>
            </div>

            <div class="zip-opt" :class="{ on: zipIncludePath }">
              <label class="zip-opt-head">
                <input type="checkbox" v-model="zipIncludePath" />
                <span class="zip-opt-title">保留压缩包内的目录层级</span>
              </label>
              <div class="zip-opt-desc">
                <b>勾选</b>：文件夹路径会写进文档名，同名的文件放在不同目录也能分开保存，分类结构不丢。<br />
                <b>不勾选</b>：只取文件名，目录信息直接丢弃；不同目录下的同名文件只导入第一份，其余会被跳过。
              </div>
            </div>

            <div class="zip-opt" :class="{ on: zipStripRoot && zipIncludePath, disabled: !zipIncludePath }">
              <label class="zip-opt-head">
                <input type="checkbox" v-model="zipStripRoot" :disabled="!zipIncludePath" />
                <span class="zip-opt-title">只有一个顶层目录时，自动去掉这一层</span>
              </label>
              <div class="zip-opt-desc">
                飞书 / 语雀导出的压缩包通常会把全部内容包在同一层目录里（如 <code>飞书导出/…</code>）。<br />
                <b>勾选</b>：去掉这层外壳，文档名更短；<b>不勾选</b>：外壳保留在文档名里。<br />
                <span class="zip-opt-note">仅当压缩包内所有文件都在同一个顶层目录下才生效；依赖上一项「保留目录层级」。</span>
              </div>
            </div>

            <div class="zip-opt" :class="{ on: zipRemoveBlank }">
              <label class="zip-opt-head">
                <input type="checkbox" v-model="zipRemoveBlank" />
                <span class="zip-opt-title">切块前去除文档中的空行</span>
              </label>
              <div class="zip-opt-desc">
                <b>勾选</b>：合并连续空行后再切块，避免切出一堆空白块，适合网页 / 飞书导出内容。<br />
                <b>不勾选</b>：保留原始排版，适合对段落位置要求高的文档。
              </div>
            </div>
          </div>

          <div class="zip-example">
            <div class="zip-example-title">举例：压缩包里的 <code>飞书导出/产品/需求评审.docx</code></div>
            <div class="zip-example-row"><span class="zip-example-tag">保留层级 ✓ 去掉顶层 ✓</span><code>产品/需求评审</code></div>
            <div class="zip-example-row"><span class="zip-example-tag">保留层级 ✓ 去掉顶层 ✗</span><code>飞书导出/产品/需求评审</code></div>
            <div class="zip-example-row"><span class="zip-example-tag">保留层级 ✗</span><code>需求评审</code></div>
          </div>

          <div class="zip-actions">
            <button class="secondary" @click="closeZipModal">取消</button>
            <button class="primary" @click="submitZipImport" :disabled="!zipFile || uploading">
              {{ uploading ? '正在导入…' : '开始导入' }}
            </button>
          </div>
        </div>
      </div>
    </transition>
</template>

<script setup>
import { ref } from 'vue'
import { post, toast } from '../../api'
import { fmtSize } from './context'
import { useKb } from './context'

const ctx = useKb()
const { canEdit, uploading } = ctx
const emit = defineEmits(['started'])

const zipModal = ref(false)
const zipFile = ref(null)
const zipInput = ref(null)
const zipDragging = ref(false)
const zipIncludePath = ref(true)
const zipStripRoot = ref(true)
const zipRemoveBlank = ref(false)
const zipOverwrite = ref(false)

function open() {
  if (!canEdit.value) {
    toast('只读访问不可使用批量导入，需要可编辑权限', 'error')
    return
  }
  zipFile.value = null
  zipDragging.value = false
  zipModal.value = true
}
function closeZipModal() {
  zipModal.value = false
  zipDragging.value = false
}
function pickZip() { zipInput.value?.click() }
function setZipFile(f) {
  if (!f) return
  const isZip = /\.zip$/i.test(f.name) || /zip/i.test(f.type || '')
  if (!isZip) {
    toast('请选择 .zip 压缩包', 'error')
    return
  }
  zipFile.value = f
}
function onZipChange(e) {
  setZipFile(e.target.files?.[0] || null)
  e.target.value = ''
}
function clearZipFile() { zipFile.value = null }
function onZipDrop(e) {
  zipDragging.value = false
  const files = e.dataTransfer?.files
  if (!files?.length) return
  if (files.length > 1) {
    toast('一次只能导入一个 ZIP 压缩包，已取第一个文件', 'info')
  }
  setZipFile(files[0])
}
function zipDragLeave(e) {
  // 拖过子元素时也会触发 dragleave，只有真正离开拖拽区才取消高亮
  if (!e.currentTarget.contains(e.relatedTarget)) zipDragging.value = false
}
async function submitZipImport() {
  if (!canEdit.value) {
    toast('只读访问不可使用批量导入，需要可编辑权限', 'error')
    closeZipModal()
    return
  }
  if (!zipFile.value || uploading.value) return
  const form = new FormData()
  form.append('file', zipFile.value)
  form.append('include_path', zipIncludePath.value ? '1' : '0')
  form.append('strip_root', zipStripRoot.value ? '1' : '0')
  form.append('remove_blank_lines', zipRemoveBlank.value ? '1' : '0')
  form.append('overwrite', zipOverwrite.value ? '1' : '0')
  uploading.value = true
  try {
    const res = await post(`/api/kbs/${ctx.kbId}/import/zip`, form)
    closeZipModal()
    emit('started', res)
  } catch (e) {
    uploading.value = false
    /* 失败原因已由 api 层统一提示（含标题） */
  }
}

defineExpose({ open })
</script>

<style scoped>
.zip-modal { max-width: 640px; padding: 22px 24px 20px; border-radius: 16px; }
.zip-head { display: flex; align-items: flex-start; gap: 12px; margin-bottom: 16px; }
.zip-head-icon {
  width: 40px; height: 40px; flex-shrink: 0; border-radius: 11px; font-size: 19px;
  display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #eef2ff, #e3e9ff); box-shadow: inset 0 0 0 1px #dbe3fb;
}
.zip-head-text { min-width: 0; flex: 1; }
.zip-head-text h3 { margin: 1px 0 4px; font-size: 17px; }
.zip-head-text p { margin: 0; font-size: 12.5px; color: var(--muted); line-height: 1.5; }
.zip-head .zip-close { flex-shrink: 0; padding: 4px 9px; font-size: 12px; }
.zip-drop {
  position: relative; border: 2px dashed #c9d2e6; border-radius: 14px; padding: 26px 18px;
  text-align: center; background: #fafbff; cursor: pointer; transition: border-color .18s, background .18s, box-shadow .18s;
}
.zip-drop:hover { border-color: var(--primary-2); background: var(--primary-soft); }
.zip-drop.dragging { border-color: var(--primary); background: var(--primary-soft); box-shadow: 0 0 0 4px rgba(79,70,229,.12); }
.zip-drop.has { padding: 14px 16px; text-align: left; background: #fff; }
.zip-drop-icon { font-size: 24px; color: var(--primary); line-height: 1; }
.zip-drop-main { margin-top: 8px; font-size: 14px; font-weight: 600; color: var(--text); }
.zip-drop-main b { color: var(--primary); }
.zip-drop-sub { margin-top: 4px; font-size: 12px; color: var(--muted); }
.zip-file { display: flex; align-items: center; gap: 12px; }
.zip-file-icon {
  width: 38px; height: 38px; flex-shrink: 0; border-radius: 10px; font-size: 18px;
  display: flex; align-items: center; justify-content: center; background: var(--primary-soft);
}
.zip-file-meta { min-width: 0; flex: 1; display: flex; flex-direction: column; gap: 2px; }
.zip-file-meta b { font-size: 13.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.zip-file-meta span { font-size: 11.5px; color: var(--muted); }
.zip-file-clear { flex-shrink: 0; padding: 4px 11px; font-size: 12px; }
.zip-support { margin: 12px 0 0; font-size: 12px; color: var(--muted); line-height: 1.65; }
.zip-support code, .zip-opt-desc code, .zip-example code {
  font-size: 11.5px; padding: 1px 5px; border-radius: 4px; background: var(--line-soft); color: var(--text-2);
}
.zip-opts { display: flex; flex-direction: column; gap: 10px; margin-top: 14px; }
.zip-opt {
  border: 1px solid var(--line); border-radius: 11px; padding: 11px 13px; background: #fff;
  transition: border-color .18s, background .18s;
}
.zip-opt.on { border-color: #c7d2fe; background: #f7f8ff; }
.zip-opt.disabled { opacity: .6; }
.zip-opt-head { display: flex; align-items: center; gap: 9px; cursor: pointer; }
.zip-opt-head input { width: 16px; height: 16px; margin: 0; flex-shrink: 0; cursor: pointer; accent-color: var(--primary); }
.zip-opt-title { font-size: 13.5px; font-weight: 600; color: var(--text); }
.zip-opt-desc { margin-top: 7px; padding-left: 25px; font-size: 12px; color: var(--text-2); line-height: 1.7; }
.zip-opt-desc b { color: var(--text); font-weight: 600; }
.zip-opt-note { display: inline-block; margin-top: 2px; color: var(--muted); }
.zip-example { margin-top: 14px; padding: 11px 13px; border-radius: 11px; background: #f4f6fb; border: 1px dashed #cdd6e8; font-size: 12px; color: var(--text-2); }
.zip-example-title { font-weight: 600; color: var(--text); margin-bottom: 7px; line-height: 1.6; }
.zip-example-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 5px; }
.zip-example-tag { color: var(--muted); min-width: 158px; font-size: 11.5px; }
.zip-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 18px; }
</style>
