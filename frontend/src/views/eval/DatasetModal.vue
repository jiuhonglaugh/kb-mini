<template>
  <!-- 评测集编辑弹窗 -->
  <div v-if="dsModal" class="modal-mask" @click.self="dsModal = false">
    <div class="modal">
      <h3>{{ dsForm.id ? '编辑评测集' : '新建评测集' }}</h3>
      <div class="field"><label>名称</label><input v-model="dsForm.name" placeholder="例如：客服问答重排回归集" /></div>
      <div class="field"><label>说明（可选）</label><input v-model="dsForm.description" placeholder="用途、语料范围等" /></div>
      <div class="field"><label>默认检索范围</label>
        <select v-model.number="dsForm.kb_id">
          <option :value="0">所有知识库（跨库）</option>
          <optgroup v-if="personalKbs.length" label="个人知识库">
            <option v-for="k in personalKbs" :key="k.id" :value="k.id">{{ k.name }}</option>
          </optgroup>
          <optgroup v-if="teamKbs.length" label="团队知识库">
            <option v-for="k in teamKbs" :key="k.id" :value="k.id">{{ k.name }}{{ k.team_name ? ' · ' + k.team_name : '' }}</option>
          </optgroup>
        </select>
      </div>
      <div class="row modal-foot">
        <button class="secondary" @click="dsModal = false">取消</button>
        <button class="primary" :disabled="!dsForm.name.trim()" @click="saveDataset">保存</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useEval } from './context'

const { dsModal, dsForm, personalKbs, teamKbs, saveDataset } = useEval()
</script>

<style scoped>
.field { margin-bottom: 14px; }
.field label { display: block; margin-bottom: 6px; }
.modal-foot { justify-content: flex-end; margin-top: 18px; }
</style>
