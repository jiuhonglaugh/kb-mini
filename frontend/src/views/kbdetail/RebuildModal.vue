<template>
    <div v-if="rebuildState" class="rebuild-mask" @click.self="closeRebuild">
      <div class="rebuild-modal">
        <h3>⟳ {{ rebuildState.title }}</h3>
        <p class="rebuild-desc">{{ rebuildState.desc }}</p>
        <div v-if="rebuildLoading" class="rb-loading">正在加载最新方法列表…</div>
        <div v-else class="rb-types">
          <div v-for="t in rebuildState.types" :key="t" class="rebuild-field">
            <label><FileText :size="12" /> {{ t }} <em>{{ TYPE_HINT[t] || '' }}</em> · 重建方法</label>
            <select v-model="rebuildMethodMap[t]">
              <option value="__kb__">跟随知识库配置</option>
              <option value="__system__">系统默认</option>
              <option v-for="m in methodsForType(chunkMethods, t)" :key="m.id" :value="m.id">{{ m.name }}</option>
            </select>
            <div class="rb-filter-hint">仅列支持 {{ t }} 的方法 · 执行失败自动回退系统默认</div>
          </div>
          <div v-for="t in rebuildState.types" :key="'p_' + t" class="rebuild-field">
            <label><FileText :size="12" /> {{ t }} <em>{{ TYPE_HINT[t] || '' }}</em> · 解析方法</label>
            <select v-model="rebuildParseMap[t]">
              <option value="__kb__">跟随知识库配置</option>
              <option value="__system__">内置解析</option>
              <option v-for="m in methodsForType(parseMethods, t)" :key="m.id" :value="m.id">{{ m.name }}</option>
            </select>
            <div class="rb-filter-hint">解析在切块前执行 · 失败自动回退内置解析</div>
          </div>
          <div v-if="!rebuildState.types.length" class="rb-none">未识别到文件类型，将使用知识库配置。</div>
        </div>
        <label class="rebuild-check">
          <input type="checkbox" v-model="rebuildRemoveBlank" /> 切块前去除文档空行（减少空白块）
        </label>
        <div class="rebuild-actions">
          <button class="secondary" @click="closeRebuild">取消</button>
          <button class="primary" @click="confirmRebuild">开始重建</button>
        </div>
      </div>
    </div>
</template>

<script setup>
import { FileText } from 'lucide-vue-next'
import { TYPE_HINT, methodsForType } from '../../filetypes'
import { useKb } from './context'

const {
  rebuildState, rebuildLoading, rebuildMethodMap, rebuildParseMap, chunkMethods, parseMethods,
  rebuildRemoveBlank, closeRebuild, confirmRebuild,
} = useKb()
</script>

<style scoped>
.rebuild-mask { position: fixed; inset: 0; background: rgba(15,20,40,.5); backdrop-filter: blur(3px); z-index: 160; display: flex; align-items: center; justify-content: center; padding: 20px; }
.rebuild-modal { width: min(480px, 100%); max-height: 86vh; overflow-y: auto; background: var(--card); border-radius: 14px; padding: 22px 24px; box-shadow: 0 24px 70px rgba(10,15,35,.4); }
.rebuild-modal h3 { margin: 0 0 6px; font-size: 17px; }
.rebuild-desc { color: var(--text-2); font-size: 12.5px; margin: 0 0 18px; line-height: 1.5; }
.rebuild-field { margin-bottom: 14px; }
.rebuild-field label { display: flex; align-items: center; gap: 5px; font-size: 12.5px; font-weight: 600; margin-bottom: 6px; color: var(--text); }
.rebuild-field label em { font-style: normal; font-weight: 400; color: var(--muted); font-size: 11px; }
.rebuild-field select { width: 100%; padding: 9px 10px; border: 1px solid var(--line); border-radius: 8px; background: var(--bg); color: var(--text); font-size: 13px; box-sizing: border-box; }
.rebuild-field .hint { font-size: 11px; color: var(--muted); margin-top: 6px; line-height: 1.45; }
.rb-types { display: flex; flex-direction: column; gap: 4px; max-height: 46vh; overflow-y: auto; padding-right: 4px; }
.rb-filter-hint { font-size: 10.5px; color: var(--muted); margin-top: 5px; }
.rb-none { font-size: 12.5px; color: var(--muted); padding: 10px 0; }
.rb-loading { font-size: 12.5px; color: var(--muted); padding: 28px 0; text-align: center; }
.rebuild-check { display: flex; align-items: center; gap: 8px; font-size: 12.5px; color: var(--text-2); cursor: pointer; margin-bottom: 20px; }
.rebuild-check input { width: 15px; height: 15px; cursor: pointer; }
.rebuild-actions { display: flex; justify-content: flex-end; gap: 10px; }
</style>
