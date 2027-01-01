<template>
  <div class="kb-detail-page">
    <div class="page-head">
      <router-link to="/kbs" class="back">← 返回知识库</router-link>
      <span class="head-name">{{ kb?.name || '知识库' }}</span>
      <span v-if="kb?.team_id" class="tag">{{ kb.team_name || '团队知识库' }}</span>
      <span v-if="kbAccess" class="tag" :class="kbAccess.can_manage_acl ? 'green' : 'amber'">我的权限：{{ kbAccess.level }}</span>
      <div class="spacer"></div>
      <router-link v-if="kb?.team_id" to="/teams" class="btn-link">🔒 团队权限设置</router-link>
    </div>

    <div class="kb-columns">
      <DocPanel />
      <PreviewPanel />
    </div>

    <LocateModal />
    <RebuildModal />
    <ZipImportModal ref="zipModalRef" @started="onZipStarted" />

    <input ref="fileInput" type="file" multiple :accept="uploadAccept" @change="onFileChange" hidden />
    <input ref="updateInput" type="file" :accept="uploadAccept" @change="onUpdatePicked" hidden />
  </div>
</template>

<script setup>
import { ref, provide, onActivated } from 'vue'
import { useRoute } from 'vue-router'
import { KB_KEY } from './kbdetail/context'
import { UPLOAD_ACCEPT } from '../filetypes'
import { useKbDocs } from './kbdetail/useKbDocs'
import { useKbPreview } from './kbdetail/useKbPreview'
import { useKbUpload } from './kbdetail/useKbUpload'
import { useKbRebuild } from './kbdetail/useKbRebuild'
import DocPanel from './kbdetail/DocPanel.vue'
import PreviewPanel from './kbdetail/PreviewPanel.vue'
import LocateModal from './kbdetail/LocateModal.vue'
import RebuildModal from './kbdetail/RebuildModal.vue'
import ZipImportModal from './kbdetail/ZipImportModal.vue'

const route = useRoute()
const kbId = route.params.id
// 上传/更新内容共用同一份可选后缀（与后端校验一致，含图片类型）
const uploadAccept = UPLOAD_ACCEPT

let previewApi = null
let rebuildApi = null
const docsApi = useKbDocs(kbId, {
  onDocChanged: (id) => previewApi?.clearIfShowing(id),
  isReindexing: (id) => !!rebuildApi?.reindexStatus?.[id]?.running,
})
previewApi = useKbPreview({ docs: docsApi.docs })
rebuildApi = useKbRebuild({
  loadDocs: docsApi.loadDocs,
  reloadKb: docsApi.reloadKb,
  batchBusy: docsApi.batchBusy,
  selectedDocs: docsApi.selectedDocs,
})
const uploadApi = useKbUpload(kbId, { loadDocs: docsApi.loadDocs, reloadKb: docsApi.reloadKb })

const zipModalRef = ref(null)
function openZipImport() { zipModalRef.value?.open() }
function onZipStarted(res) { uploadApi.startZipImport(res) }

const { kb, kbAccess, updateInput, onUpdatePicked, reloadAll } = docsApi
const { fileInput, onFileChange } = uploadApi

const ctx = { kbId, ...docsApi, ...previewApi, ...uploadApi, ...rebuildApi, openZipImport }
provide(KB_KEY, ctx)

// keep-alive 缓存：首次进入与每次切回都刷新知识库信息、权限与文档列表
onActivated(reloadAll)
</script>

<style scoped>
.kb-detail-page { height: 100%; min-height: 0; display: flex; flex-direction: column; }
.page-head { margin-bottom: 12px; flex-shrink: 0; display: flex; align-items: center; gap: 12px; }
.back { color: var(--primary); font-size: 13px; font-weight: 600; }
.head-name { font-size: 16px; font-weight: 700; color: var(--text); }
.btn-link { color: var(--primary); font-size: 13px; font-weight: 600; text-decoration: none; padding: 6px 10px; border: 1px solid var(--line); border-radius: 8px; }
.btn-link:hover { background: var(--primary-soft); text-decoration: none; }
.kb-columns { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 20px; flex: 1; min-height: 0; align-items: stretch; }

@media (max-width: 1100px) {
  .kb-columns { grid-template-columns: 1fr; }
}
</style>
