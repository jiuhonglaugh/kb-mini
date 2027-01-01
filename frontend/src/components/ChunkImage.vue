<template>
  <div v-if="imgKey && docId" class="ci-wrap">
    <button
      v-if="src"
      type="button"
      class="ci-thumb"
      :title="alt ? alt + '（点击查看原图）' : '点击查看原图'"
      @click.stop="zoom = true"
    >
      <img :src="src" :alt="alt || '文档内嵌图片'" />
      <span class="ci-badge">🖼 原图</span>
    </button>
    <div v-else-if="failed" class="ci-state err">原图加载失败（文档可能已删除或无权限）</div>
    <div v-else class="ci-state">图片加载中…</div>

    <Teleport to="body">
      <div v-if="zoom && src" class="ci-mask" @click.self="zoom = false">
        <div class="ci-view">
          <div class="ci-view-head">
            <span class="ci-view-title">{{ alt || '文档内嵌图片' }}</span>
            <span class="spacer"></span>
            <button type="button" class="ci-view-close" @click="zoom = false">✕ 关闭（Esc）</button>
          </div>
          <div class="ci-view-body"><img :src="src" :alt="alt || '文档内嵌图片'" /></div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import { getSessionToken } from '../api'

/**
 * 图片块原图（召回 / 引用条目里的图片块）：按 doc_id + img_key 取文档内嵌图片。
 * 走 fetch + blob URL，默认带 cookie（与其它接口同源登录态一致）；cookie 不可用时用本地备份 token 重试。
 * 点击缩略图弹出大图预览，Esc 或点遮罩关闭。
 */
const props = defineProps({
  docId: { type: [Number, String], default: null },
  imgKey: { type: String, default: '' },
  alt: { type: String, default: '' },
})

const src = ref('')
const failed = ref(false)
const zoom = ref(false)
let objUrl = ''
let seq = 0

function revoke() {
  if (objUrl) {
    try { URL.revokeObjectURL(objUrl) } catch { /* ignore */ }
    objUrl = ''
  }
}

async function load() {
  const mine = ++seq
  src.value = ''
  failed.value = false
  zoom.value = false
  revoke()
  if (!props.imgKey || !props.docId) return
  const url = `/api/documents/${props.docId}/assets/${encodeURIComponent(props.imgKey)}`
  try {
    let resp = await fetch(url, { credentials: 'include' })
    if (resp.status === 401) {
      const token = getSessionToken()
      if (token) resp = await fetch(url, { credentials: 'include', headers: { Authorization: `Bearer ${token}` } })
    }
    if (!resp.ok) throw new Error('HTTP ' + resp.status)
    const blob = await resp.blob()
    if (mine !== seq) return  // 期间又切换了图片，丢弃旧结果
    objUrl = URL.createObjectURL(blob)
    src.value = objUrl
  } catch {
    if (mine === seq) failed.value = true
  }
}

function onKey(e) {
  if (e.key === 'Escape') zoom.value = false
}

watch(() => [props.docId, props.imgKey], load, { immediate: true })
watch(zoom, (on) => {
  if (on) window.addEventListener('keydown', onKey)
  else window.removeEventListener('keydown', onKey)
})
onBeforeUnmount(() => {
  seq++
  window.removeEventListener('keydown', onKey)
  revoke()
})
</script>

<style scoped>
.ci-wrap { flex-shrink: 0; margin-top: 6px; }
.ci-thumb {
  position: relative; display: inline-block; padding: 0; border: 1px solid var(--line-soft);
  border-radius: 9px; background: #fff; cursor: zoom-in; overflow: hidden; max-width: 100%;
  line-height: 0;
}
.ci-thumb img { display: block; max-width: 100%; max-height: 180px; object-fit: contain; }
.ci-thumb:hover { border-color: var(--primary); }
.ci-badge {
  position: absolute; right: 6px; bottom: 6px; padding: 2px 7px; border-radius: 999px;
  background: rgba(20, 22, 35, .62); color: #fff; font-size: 11px; line-height: 1.6;
}
.ci-state { padding: 8px 10px; border: 1px dashed var(--line-soft); border-radius: 9px; font-size: 12px; color: var(--muted); }
.ci-state.err { color: #a86a00; border-color: #ffd591; background: #fff7e6; }

.ci-mask {
  position: fixed; inset: 0; z-index: 900; display: flex; align-items: center; justify-content: center;
  padding: 24px; background: rgba(20, 22, 35, .62);
}
.ci-view {
  display: flex; flex-direction: column; max-width: min(1180px, 96vw); max-height: 94vh;
  background: #fff; border-radius: 12px; overflow: hidden; box-shadow: 0 18px 48px rgba(0,0,0,.28);
}
.ci-view-head { display: flex; align-items: center; gap: 8px; padding: 9px 12px; border-bottom: 1px solid var(--line-soft); font-size: 12.5px; }
.ci-view-title { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.spacer { flex: 1; }
.ci-view-close { border: none; background: transparent; color: var(--primary); font-size: 12px; font-weight: 600; cursor: pointer; padding: 4px 8px; border-radius: 7px; }
.ci-view-close:hover { background: var(--primary-soft); }
.ci-view-body { padding: 12px; overflow: auto; background: #f6f7fb; }
.ci-view-body img { display: block; max-width: 100%; height: auto; margin: 0 auto; }
</style>
