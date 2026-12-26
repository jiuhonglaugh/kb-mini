<template>
    <div v-if="locateModalOpen" class="locate-mask" @click.self="closeLocate">
      <div class="locate-modal">
        <div class="locate-modal-head">
          <h3>📍 定位到原文 · {{ currentDoc }}</h3>
          <button class="secondary" @click="closeLocate">关闭</button>
        </div>
        <div class="locate-modal-body">
          <SourcePreview v-if="locateDoc" :doc="locateDoc" :focus="locateFocus" :page-size="previewPageSize" :show-download="false" />
        </div>
      </div>
    </div>
</template>

<script setup>
import SourcePreview from '../../components/SourcePreview.vue'
import { useKb } from './context'

const { locateModalOpen, currentDoc, closeLocate, locateDoc, locateFocus, previewPageSize } = useKb()
</script>

<style scoped>
.locate-mask { position: fixed; inset: 0; background: rgba(15,20,40,.55); z-index: 100; display: flex; align-items: center; justify-content: center; padding: 24px; }
.locate-modal { width: min(900px, 96vw); max-height: 88vh; display: flex; flex-direction: column; background: var(--bg); border-radius: 14px; box-shadow: 0 24px 70px rgba(10,15,35,.4); overflow: hidden; }
.locate-modal-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 16px 22px; border-bottom: 1px solid var(--line); flex-shrink: 0; }
.locate-modal-head h3 { margin: 0; font-size: 16px; }
.locate-modal-body { padding: 16px 22px 22px; overflow: auto; }
</style>
