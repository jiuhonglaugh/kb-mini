<template>
  <!-- 运行参数 -->
  <div class="card">
    <div class="section-title"><h3>▶ 运行评测</h3></div>
    <div class="run-params">
      <label>模式
        <select v-model="runForm.mode">
          <option value="ab">A/B 对比（未重排 vs 已重排）</option>
          <option value="recall">仅未重排（基线）</option>
          <option value="rerank">仅已重排</option>
        </select>
      </label>
      <label>Top-K <input v-model.number="runForm.top_k" type="number" min="1" max="20" @input="touched.top_k = true" /></label>
      <label>阈值 <input v-model.number="runForm.threshold" type="number" step="0.05" min="0" max="1" @input="touched.threshold = true" /></label>
      <label class="check-inline"><input v-model="runForm.hybrid" type="checkbox" @change="touched.hybrid = true" /> 混合检索</label>
      <label>向量化接口
        <select v-model="runForm.embed_profile_id">
          <option value="">各库自身绑定</option>
          <option v-for="p in embProfiles" :key="p.id" :value="p.id">{{ p.name }} · {{ p.model || '自动' }}</option>
        </select>
      </label>
      <label>重排序接口
        <select v-model="runForm.rerank_profile_id">
          <option value="">自动选择（团队默认 → 个人默认）</option>
          <optgroup v-if="rerankProfiles.length" label="个人接口">
            <option v-for="p in rerankProfiles" :key="p.id" :value="p.id">{{ p.name }} · {{ p.model || '重排模型' }}</option>
          </optgroup>
          <optgroup v-for="g in teamRerankGroups" :key="g.teamId" :label="g.teamName">
            <option v-for="p in g.profiles" :key="p.id" :value="p.id">{{ p.name }} · {{ p.model || '重排模型' }}</option>
          </optgroup>
        </select>
      </label>
    </div>
    <ParamsSourceBar :items="runParams" />
    <div class="row run-actions">
      <button class="primary" :disabled="running || !currentDs.case_count" @click="startRun">
        {{ running ? '⏳ 评测进行中…' : '▶ 开始评测' }}
      </button>
      <span class="hint">
        {{ running ? '正在逐题执行两轮检索（含真实 Embedding/Rerank 调用），请稍候…' : `共 ${currentDs.case_count} 条用例，A/B 模式将执行 ${currentDs.case_count * 2} 次检索` }}
      </span>
    </div>
  </div>
</template>

<script setup>
import ParamsSourceBar from '../../components/layout/ParamsSourceBar.vue'
import { useEval } from './context'

const {
  runForm, touched, running, currentDs, runParams, embProfiles, rerankProfiles, teamRerankGroups, startRun,
} = useEval()
</script>

<style scoped>
.run-params { display: grid; grid-template-columns: repeat(3, minmax(150px, 1fr)); gap: 12px; }
.check-inline { display: flex; align-items: center; gap: 8px; align-self: end; padding-bottom: 10px; }
.check-inline input { width: auto; }
.run-actions { margin-top: 14px; flex-wrap: wrap; }

@media (max-width: 1080px) {
  .run-params { grid-template-columns: repeat(2, 1fr); }
}
</style>
